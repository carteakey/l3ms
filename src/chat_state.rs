//! Chat state ownership: conversation history, streaming lifecycle, model
//! selection, endpoint connection state, and session/prompt modals.

use std::{
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc,
    },
    time::{Duration, Instant},
};

use ratatui::widgets::{ListState, TableState};

use crate::{
    app::{
        clamp_table_selection, select_next_list, select_next_table, select_previous_list,
        select_previous_table,
    },
    chat::{split_think_blocks, ChatClient, ChatCompletion, ChatModelInventory, ChatRequest},
    chat_composer::ChatComposer,
    chat_history::ChatHistory,
    llama_swap::SwapModel,
    state_store::{ChatSession, ChatSessionSummary},
    ui::chat_picker::ChatModelPickerState,
};

pub(crate) const MAX_CHAT_PREVIEW_BYTES: usize = 64 * 1024;
const ANIMATION_ACTIVE_TICKS: u64 = 16;
const MIN_MAX_TOKENS: u32 = 128;
const MAX_MAX_TOKENS: u32 = 65_536;
const MAX_TEMPERATURE: f64 = 10.0;

/// App-owned mirror of `ui::chat::ChatTurnMeta` for one history record.
/// `turn_meta` stays aligned by index with `history.records()`
/// for records created through send/finish/load; older records loaded or
/// pushed without meta simply render without a badge block.
#[derive(Debug, Clone, Default, PartialEq)]
pub struct OwnedChatTurnMeta {
    pub model: Option<String>,
    pub reasoning: String,
    pub tok_s: Option<f64>,
    pub elapsed_secs: Option<f64>,
}

/// Self-contained owner for all Chat view state, connection state, active
/// streaming requests, and session/prompt modal state.
pub struct ChatState {
    pub composer: ChatComposer,
    pub model_picker: ChatModelPickerState,
    pub history: ChatHistory,
    pub turn_meta: Vec<OwnedChatTurnMeta>,
    pub streaming: String,
    pub streaming_reasoning: String,
    pub pending_started: Option<Instant>,
    pub pending_model: Option<String>,
    pub ttft: Option<Duration>,
    pub stream_chunks: u64,
    /// Context the conversation took at the last reply, if the server said.
    pub context_tokens: Option<u64>,
    pub scroll_from_bottom: usize,
    pub pending: bool,
    pub endpoint_draft: String,
    pub endpoint_committed: Option<String>,
    pub client: Option<ChatClient>,
    pub models: Vec<SwapModel>,
    pub non_chat_model_ids: Vec<String>,
    pub model_state: TableState,
    pub connection_pending: bool,
    pub connection_request_id: u64,
    pub stream_request_id: u64,
    pub stream_cancellation: Option<Arc<AtomicBool>>,
    pub system_prompt: String,
    pub temperature: f64,
    pub max_tokens: u32,
    pub thinking: bool,
    pub show_reasoning: bool,
    pub model_changed_tick: u64,
    pub sessions: Vec<ChatSessionSummary>,
    pub sessions_state: TableState,
    pub show_sessions: bool,
    pub session_pending: bool,
    pub prompts: Vec<String>,
    pub prompts_state: ListState,
    pub show_prompts: bool,
    pub handoff_pending: Option<usize>,
}

impl Default for ChatState {
    fn default() -> Self {
        Self::new()
    }
}

impl ChatState {
    /// Initialize chat state using `LLAMA_SWAP_URL` (falling back to
    /// `DEFAULT_BASE_URL`) as the draft endpoint.
    pub fn new() -> Self {
        Self {
            composer: ChatComposer::new(),
            model_picker: ChatModelPickerState::default(),
            history: ChatHistory::default(),
            turn_meta: Vec::new(),
            streaming: String::new(),
            streaming_reasoning: String::new(),
            pending_started: None,
            pending_model: None,
            ttft: None,
            stream_chunks: 0,
            context_tokens: None,
            scroll_from_bottom: 0,
            pending: false,
            endpoint_draft: crate::llama_swap::default_endpoint(),
            endpoint_committed: None,
            client: None,
            models: Vec::new(),
            non_chat_model_ids: Vec::new(),
            model_state: TableState::default().with_selected(Some(0)),
            connection_pending: false,
            connection_request_id: 0,
            stream_request_id: 0,
            stream_cancellation: None,
            system_prompt: String::new(),
            temperature: 0.8,
            max_tokens: 2048,
            thinking: false,
            show_reasoning: false,
            model_changed_tick: 0,
            sessions: Vec::new(),
            sessions_state: TableState::default().with_selected(Some(0)),
            show_sessions: false,
            session_pending: false,
            prompts: Vec::new(),
            prompts_state: ListState::default().with_selected(Some(0)),
            show_prompts: false,
            handoff_pending: None,
        }
    }

    /// Return true when a background connection probe, streaming request, or
    /// session operation is currently active.
    pub fn is_busy(&self) -> bool {
        self.connection_pending || self.has_active_request_or_session()
    }

    /// Return true when a streaming request or session load/save is active.
    pub fn has_active_request_or_session(&self) -> bool {
        self.pending || self.stream_cancellation.is_some() || self.session_pending
    }

    /// Return true while Chat UI animations (spinner or recent model flash)
    /// should redraw at the faster frame interval.
    pub fn is_animating(&self, anim_tick: u64) -> bool {
        self.pending
            || self.connection_pending
            || anim_tick.saturating_sub(self.model_changed_tick) < ANIMATION_ACTIVE_TICKS
    }

    /// Begin a new connection/model-refresh probe and return its request ID.
    pub fn begin_connection_probe(&mut self) -> u64 {
        self.connection_request_id = self.connection_request_id.wrapping_add(1);
        self.connection_pending = true;
        self.connection_request_id
    }

    /// Commit endpoint, client, and model inventory when `request_id` matches
    /// the latest connection probe.
    pub fn apply_connected(
        &mut self,
        request_id: u64,
        endpoint: String,
        client: ChatClient,
        inventory: ChatModelInventory,
    ) -> bool {
        if request_id != self.connection_request_id {
            return false;
        }
        self.connection_pending = false;
        self.endpoint_draft = endpoint.clone();
        self.endpoint_committed = Some(endpoint);
        self.client = Some(client);
        self.models = inventory.models;
        self.non_chat_model_ids = inventory.non_chat_model_ids;
        self.initialize_model_selection();
        true
    }

    /// Clear pending connection and handoff flags when `request_id` matches
    /// the latest connection probe.
    pub fn fail_connection(&mut self, request_id: u64) -> bool {
        if request_id != self.connection_request_id {
            return false;
        }
        self.connection_pending = false;
        self.handoff_pending = None;
        true
    }

    /// Drop the connected client and cached model inventory after terminating
    /// an externally detected server.
    pub fn clear_client_inventory(&mut self) {
        self.client = None;
        self.models.clear();
        self.non_chat_model_ids.clear();
    }

    /// Cancel an active streaming response, invalidating any in-flight events.
    pub fn cancel_request(&mut self) -> bool {
        if !self.pending {
            return false;
        }
        if let Some(cancellation) = self.stream_cancellation.take() {
            cancellation.store(true, Ordering::Release);
        }
        self.stream_request_id = self.stream_request_id.wrapping_add(1);
        self.pending = false;
        self.streaming.clear();
        self.streaming_reasoning.clear();
        self.pending_started = None;
        self.pending_model = None;
        true
    }

    /// Cancel any active stream and clear conversation history and buffers.
    pub fn clear_conversation(&mut self) {
        self.cancel_request();
        self.history.clear();
        self.turn_meta.clear();
        self.context_tokens = None;
        self.reset_stream_state();
    }

    fn reset_stream_state(&mut self) {
        self.streaming.clear();
        self.streaming_reasoning.clear();
        self.pending_started = None;
        self.pending_model = None;
        self.ttft = None;
        self.stream_chunks = 0;
        self.scroll_from_bottom = 0;
    }

    /// Rebuild `turn_meta` 1:1 with history records, splitting inline think
    /// blocks out of assistant records into meta reasoning and leaving only
    /// visible content in the record.
    pub fn rebuild_turn_meta(&mut self) {
        let records = self.history.records().to_vec();
        self.history.clear();
        self.turn_meta.clear();
        self.context_tokens = None;
        for message in records {
            if message.role == "assistant" {
                let (reasoning, visible) = split_think_blocks(&message.content);
                self.history.push("assistant", visible);
                self.turn_meta.push(OwnedChatTurnMeta {
                    reasoning,
                    ..OwnedChatTurnMeta::default()
                });
            } else {
                self.history
                    .push(message.role.clone(), message.content.clone());
                self.turn_meta.push(OwnedChatTurnMeta::default());
            }
        }
    }

    /// Record the user prompt, reset live stream counters, and return the
    /// request ID, cancellation flag, and outbound `ChatRequest`.
    pub fn begin_request(
        &mut self,
        model_id: String,
        prompt: String,
    ) -> (u64, Arc<AtomicBool>, ChatRequest) {
        self.history.push("user", prompt);
        self.turn_meta.push(OwnedChatTurnMeta::default());
        self.reset_stream_state();
        self.pending_started = Some(Instant::now());
        self.pending_model = Some(model_id.clone());
        self.pending = true;
        self.stream_request_id = self.stream_request_id.wrapping_add(1);
        let request_id = self.stream_request_id;
        let cancellation = Arc::new(AtomicBool::new(false));
        self.stream_cancellation = Some(Arc::clone(&cancellation));

        let mut request = ChatRequest::new(model_id, self.history.request_messages());
        request.system_prompt = self.system_prompt.clone();
        request.temperature = self.temperature;
        request.max_tokens = self.max_tokens;
        request.thinking = self.thinking;
        (request_id, cancellation, request)
    }

    /// Append a reasoning delta if `request_id` matches the active stream.
    pub fn apply_reasoning_delta(&mut self, request_id: u64, delta: &str) -> bool {
        self.record_stream_delta(request_id, delta, true)
    }

    /// Append a content delta if `request_id` matches the active stream.
    pub fn apply_content_delta(&mut self, request_id: u64, delta: &str) -> bool {
        self.record_stream_delta(request_id, delta, false)
    }

    fn record_stream_delta(&mut self, request_id: u64, delta: &str, is_reasoning: bool) -> bool {
        if self.stream_request_id != request_id {
            return false;
        }
        if self.ttft.is_none() {
            self.ttft = Some(
                self.pending_started
                    .map_or_else(|| Duration::ZERO, |started| started.elapsed()),
            );
        }
        self.stream_chunks = self.stream_chunks.saturating_add(1);
        let target = if is_reasoning {
            &mut self.streaming_reasoning
        } else {
            &mut self.streaming
        };
        append_bounded_text(target, delta, MAX_CHAT_PREVIEW_BYTES);
        true
    }

    /// Finalize an active stream if `request_id` matches the current request,
    /// returning `None` when stale, `Some(Ok(status))` on completion, or
    /// `Some(Err(error))` on failure.
    pub fn finish_stream(
        &mut self,
        request_id: u64,
        result: Result<ChatCompletion, String>,
    ) -> Option<Result<String, String>> {
        if self.stream_request_id != request_id {
            return None;
        }
        self.pending = false;
        self.stream_cancellation = None;
        self.pending_started = None;
        let pending_model = self.pending_model.take();
        let outcome = match result {
            Ok(completion) => {
                self.context_tokens = completion.context_tokens.or(self.context_tokens);
                let status = match (completion.completion_tokens, completion.tokens_per_second()) {
                    (Some(tokens), Some(rate)) => {
                        format!("Chat response: {tokens} tokens · {rate:.1} tok/s")
                    }
                    _ => format!(
                        "Chat response received in {:.1}s",
                        completion.elapsed.as_secs_f64()
                    ),
                };
                let tok_s = completion.tokens_per_second();
                let elapsed_secs = completion.elapsed.as_secs_f64();
                let content = if completion.content.is_empty() {
                    "[reasoning only — press v to inspect]".to_owned()
                } else {
                    completion.content
                };
                self.history.push("assistant", content);
                self.turn_meta.push(OwnedChatTurnMeta {
                    model: pending_model.or_else(|| self.selected_model().map(|model| model.id)),
                    reasoning: completion.reasoning,
                    tok_s,
                    elapsed_secs: Some(elapsed_secs),
                });
                Ok(status)
            }
            Err(error) => Err(error),
        };
        self.streaming.clear();
        self.streaming_reasoning.clear();
        Some(outcome)
    }

    /// Approximate live decode throughput from stream chunk cadence after TTFT.
    pub fn live_tok_s(&self) -> Option<f64> {
        match (self.pending_started, self.ttft) {
            (Some(started), Some(ttft)) => {
                let since_first = started.elapsed().saturating_sub(ttft);
                let secs = since_first.as_secs_f64();
                (secs > 0.0 && self.stream_chunks > 0).then(|| self.stream_chunks as f64 / secs)
            }
            _ => None,
        }
    }

    /// Indices into `self.models` for models eligible for Chat selection.
    pub fn picker_model_indices(&self) -> Vec<usize> {
        self.models
            .iter()
            .enumerate()
            .filter(|(_, model)| {
                !self
                    .non_chat_model_ids
                    .iter()
                    .any(|non_chat_id| non_chat_id == &model.id)
            })
            .map(|(index, _)| index)
            .collect()
    }

    /// Initialize model selection to the first loaded chat-eligible model,
    /// or the first eligible model if none are loaded.
    pub fn initialize_model_selection(&mut self) {
        let selectable = self.picker_model_indices();
        let selected = selectable
            .iter()
            .position(|&model_index| self.models[model_index].state == "loaded")
            .or_else(|| (!selectable.is_empty()).then_some(0));
        self.model_state.select(selected);
    }

    /// Currently selected chat-eligible model, if any.
    pub fn selected_model(&self) -> Option<SwapModel> {
        let selectable = self.picker_model_indices();
        let model_index = *selectable.get(self.model_state.selected()?)?;
        self.models.get(model_index).cloned()
    }

    /// Select a chat-eligible model by exact ID and record `anim_tick`.
    pub fn select_model_id(&mut self, id: &str, anim_tick: u64) -> bool {
        let Some(position) = self
            .picker_model_indices()
            .iter()
            .position(|&index| self.models[index].id == id)
        else {
            return false;
        };
        self.model_state.select(Some(position));
        self.model_changed_tick = anim_tick;
        true
    }

    /// Move selection to the previous chat-eligible model and return it.
    pub fn select_previous_model(&mut self, anim_tick: u64) -> Option<SwapModel> {
        self.step_model(false, anim_tick)
    }

    /// Move selection to the next chat-eligible model and return it.
    pub fn select_next_model(&mut self, anim_tick: u64) -> Option<SwapModel> {
        self.step_model(true, anim_tick)
    }

    fn step_model(&mut self, forward: bool, anim_tick: u64) -> Option<SwapModel> {
        let count = self.picker_model_indices().len();
        if forward {
            select_next_table(&mut self.model_state, count);
        } else {
            select_previous_table(&mut self.model_state, count);
        }
        self.model_changed_tick = anim_tick;
        self.selected_model()
    }

    /// Scroll the chat transcript up by `lines`.
    pub fn scroll_up(&mut self, lines: usize) {
        self.scroll_from_bottom = self.scroll_from_bottom.saturating_add(lines);
    }

    /// Scroll the chat transcript down by `lines`.
    pub fn scroll_down(&mut self, lines: usize) {
        self.scroll_from_bottom = self.scroll_from_bottom.saturating_sub(lines);
    }

    /// Jump to the bottom of the chat transcript.
    pub fn scroll_to_bottom(&mut self) {
        self.scroll_from_bottom = 0;
    }

    /// Jump to the top of the chat transcript.
    pub fn scroll_to_top(&mut self) {
        self.scroll_from_bottom = usize::MAX / 2;
    }

    /// Toggle whether reasoning blocks are expanded in the transcript.
    pub fn toggle_show_reasoning(&mut self) -> bool {
        self.show_reasoning = !self.show_reasoning;
        self.show_reasoning
    }

    /// Set or toggle whether the `/think` prefix is sent with prompts.
    pub fn set_thinking(&mut self, value: Option<bool>) -> bool {
        self.thinking = value.unwrap_or(!self.thinking);
        self.thinking
    }

    /// Clamp and store sampling temperature.
    pub fn set_temperature(&mut self, value: f64) -> f64 {
        self.temperature = value.clamp(0.0, MAX_TEMPERATURE);
        self.temperature
    }

    /// Adjust sampling temperature by `delta`, clamped to `[0.0, 10.0]`.
    pub fn adjust_temperature(&mut self, delta: f64) -> f64 {
        self.set_temperature(self.temperature + delta)
    }

    /// Clamp and store `max_tokens`.
    pub fn set_max_tokens(&mut self, value: u32) -> u32 {
        self.max_tokens = value.clamp(MIN_MAX_TOKENS, MAX_MAX_TOKENS);
        self.max_tokens
    }

    /// Halve `max_tokens` down to `MIN_MAX_TOKENS`.
    pub fn halve_max_tokens(&mut self) -> u32 {
        self.set_max_tokens(self.max_tokens / 2)
    }

    /// Double `max_tokens` up to `MAX_MAX_TOKENS`.
    pub fn double_max_tokens(&mut self) -> u32 {
        self.set_max_tokens(self.max_tokens.saturating_mul(2))
    }

    /// Update the cached list of saved chat sessions and clamp table selection.
    pub fn apply_sessions_listed(&mut self, sessions: Vec<ChatSessionSummary>) {
        self.sessions = sessions;
        clamp_table_selection(&mut self.sessions_state, self.sessions.len());
    }

    /// Replace the active conversation with `session`, rebuild turn metadata,
    /// reset stream buffers, and close the sessions modal. Returns `(saved, count)`.
    pub fn apply_session_loaded(&mut self, session: ChatSession) -> (String, usize) {
        let count = session.history.len();
        let saved = session.saved.clone();
        self.history.replace_with_session(session);
        self.rebuild_turn_meta();
        self.reset_stream_state();
        self.show_sessions = false;
        (saved, count)
    }

    /// Select the previous saved chat session row.
    pub fn select_previous_session(&mut self) {
        select_previous_table(&mut self.sessions_state, self.sessions.len());
    }

    /// Select the next saved chat session row.
    pub fn select_next_session(&mut self) {
        select_next_table(&mut self.sessions_state, self.sessions.len());
    }

    /// File name of the currently selected saved chat session, if any.
    pub fn selected_session_file_name(&self) -> Option<String> {
        let index = self.sessions_state.selected()?;
        self.sessions
            .get(index)
            .map(|session| session.file_name.clone())
    }

    /// Open the saved-prompts modal with `prompts` and reset selection to row 0.
    pub fn open_prompts_list(&mut self, prompts: Vec<String>) {
        self.prompts = prompts;
        self.prompts_state.select(Some(0));
        self.show_prompts = true;
    }

    /// Select the previous saved system prompt row.
    pub fn select_previous_prompt(&mut self) {
        select_previous_list(&mut self.prompts_state, self.prompts.len());
    }

    /// Select the next saved system prompt row.
    pub fn select_next_prompt(&mut self) {
        select_next_list(&mut self.prompts_state, self.prompts.len());
    }

    /// Name of the currently selected saved system prompt, if any.
    pub fn selected_prompt_name(&self) -> Option<String> {
        let index = self.prompts_state.selected()?;
        self.prompts.get(index).cloned()
    }

    /// Close all chat overlay modals (sessions, prompts, model picker).
    pub fn close_modals(&mut self) {
        self.show_sessions = false;
        self.show_prompts = false;
        self.model_picker.close();
    }
}

pub(crate) fn append_bounded_text(target: &mut String, addition: &str, max_bytes: usize) {
    target.push_str(addition);
    if target.len() <= max_bytes {
        return;
    }
    if max_bytes == 0 {
        target.clear();
        return;
    }
    let mut remove = target.len() - max_bytes;
    while remove < target.len() && !target.is_char_boundary(remove) {
        remove += 1;
    }
    target.drain(..remove);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::state_store::ChatMessage;

    fn test_model(id: &str, state: &str) -> SwapModel {
        SwapModel {
            id: id.into(),
            state: state.into(),
            name: String::new(),
            description: String::new(),
            created: None,
            disabled: false,
            size_bytes: None,
        }
    }

    #[test]
    fn picker_skips_known_non_chat_models_but_preserves_unknown_and_text_models() {
        let mut chat = ChatState::new();
        chat.models = vec![
            test_model("loaded-decision", "loaded"),
            test_model("image-output", "loaded"),
            test_model("audio-output", "loaded"),
            test_model("embedding-output", "loaded"),
            // Accepts image input but returns text, so it remains valid for Chat.
            test_model("text-image", "loaded"),
            // Unknown output metadata and older metadata-less entries fail open.
            test_model("custom-output", "loaded"),
            test_model("legacy-model", "unloaded"),
            test_model("chat-loaded", "loaded"),
            test_model("chat-unloaded", "unloaded"),
        ];
        chat.non_chat_model_ids = vec![
            "loaded-decision".into(),
            "image-output".into(),
            "audio-output".into(),
            "embedding-output".into(),
        ];

        chat.initialize_model_selection();
        assert_eq!(chat.selected_model().unwrap().id, "text-image");
        assert_eq!(chat.models.len(), 9);
        assert_eq!(chat.picker_model_indices(), [4, 5, 6, 7, 8]);

        chat.select_previous_model(10);
        assert_eq!(chat.selected_model().unwrap().id, "chat-unloaded");
        assert_eq!(chat.model_changed_tick, 10);
        chat.select_next_model(11);
        assert_eq!(chat.selected_model().unwrap().id, "text-image");
        assert_eq!(chat.model_changed_tick, 11);

        chat.models.truncate(4);
        chat.initialize_model_selection();
        chat.select_next_model(12);
        assert!(chat.selected_model().is_none());
        assert_eq!(chat.models.len(), 4);
    }

    #[test]
    fn select_model_id_updates_selection_and_tick() {
        let mut chat = ChatState::new();
        chat.models = vec![
            test_model("decision-engine", "loaded"),
            test_model("first", "loaded"),
            test_model("second", "unloaded"),
        ];
        chat.non_chat_model_ids = vec!["decision-engine".into()];
        chat.initialize_model_selection();
        assert_eq!(chat.selected_model().unwrap().id, "first");

        assert!(chat.select_model_id("second", 42));
        assert_eq!(chat.selected_model().unwrap().id, "second");
        assert_eq!(chat.model_changed_tick, 42);

        assert!(!chat.select_model_id("decision-engine", 99));
        assert_eq!(chat.selected_model().unwrap().id, "second");
        assert_eq!(chat.model_changed_tick, 42);
    }

    #[test]
    fn request_lifecycle_tracks_deltas_completion_and_cancellation() {
        let mut chat = ChatState::new();
        chat.system_prompt = "be concise".into();
        chat.temperature = 0.4;
        chat.max_tokens = 512;
        chat.thinking = true;

        let (req_id, cancel_flag, request) =
            chat.begin_request("local-chat".into(), "hello".into());
        assert!(chat.pending);
        assert_eq!(chat.history.records().len(), 1);
        assert_eq!(chat.turn_meta.len(), 1);
        assert_eq!(request.model, "local-chat");
        assert_eq!(request.system_prompt, "be concise");
        assert_eq!(request.temperature, 0.4);
        assert_eq!(request.max_tokens, 512);
        assert!(request.thinking);
        assert!(!cancel_flag.load(Ordering::Acquire));

        assert!(!chat.apply_content_delta(req_id.wrapping_sub(1), "stale"));
        assert!(chat.apply_reasoning_delta(req_id, "step 1 "));
        assert!(chat.apply_content_delta(req_id, "hi"));
        assert_eq!(chat.streaming_reasoning, "step 1 ");
        assert_eq!(chat.streaming, "hi");
        assert_eq!(chat.stream_chunks, 2);
        assert!(chat.ttft.is_some());

        assert!(chat
            .finish_stream(
                req_id.wrapping_sub(1),
                Ok(ChatCompletion {
                    content: "stale".into(),
                    reasoning: String::new(),
                    completion_tokens: Some(1),
                    context_tokens: None,
                    elapsed: Duration::from_secs(1),
                    ttft: None,
                }),
            )
            .is_none());

        let outcome = chat
            .finish_stream(
                req_id,
                Ok(ChatCompletion {
                    content: "hi there".into(),
                    reasoning: "step 1 done".into(),
                    completion_tokens: Some(4),
                    context_tokens: None,
                    elapsed: Duration::from_secs(2),
                    ttft: Some(Duration::from_millis(20)),
                }),
            )
            .unwrap();
        assert!(outcome.unwrap().contains("4 tokens"));
        assert!(!chat.pending);
        assert!(chat.streaming.is_empty());
        assert!(chat.streaming_reasoning.is_empty());
        assert_eq!(chat.history.records().len(), 2);
        assert_eq!(chat.turn_meta[1].model.as_deref(), Some("local-chat"));
        assert_eq!(chat.turn_meta[1].reasoning, "step 1 done");
        assert_eq!(chat.turn_meta[1].tok_s, Some(2.0));

        let (req2, cancel2, _) = chat.begin_request("local-chat".into(), "again".into());
        assert!(chat.cancel_request());
        assert!(!chat.cancel_request());
        assert!(cancel2.load(Ordering::Acquire));
        assert!(!chat.pending);
        assert_ne!(chat.stream_request_id, req2);

        chat.clear_conversation();
        assert!(chat.history.is_empty());
        assert!(chat.turn_meta.is_empty());
        assert_eq!(chat.stream_chunks, 0);
        assert_eq!(chat.scroll_from_bottom, 0);
    }

    #[test]
    fn session_loaded_splits_think_blocks_into_turn_meta() {
        let mut chat = ChatState::new();
        chat.streaming = "leftover".into();
        chat.scroll_from_bottom = 12;
        chat.show_sessions = true;

        let (saved, count) = chat.apply_session_loaded(ChatSession {
            saved: "2026-01-01T00:00:00Z".to_owned(),
            history: vec![
                ChatMessage {
                    role: "user".to_owned(),
                    content: "question".to_owned(),
                },
                ChatMessage {
                    role: "assistant".to_owned(),
                    content: "<think>deep</think>visible answer".to_owned(),
                },
                ChatMessage {
                    role: "assistant".to_owned(),
                    content: "plain".to_owned(),
                },
            ],
        });

        assert_eq!(saved, "2026-01-01T00:00:00Z");
        assert_eq!(count, 3);
        assert!(!chat.show_sessions);
        assert!(chat.streaming.is_empty());
        assert_eq!(chat.scroll_from_bottom, 0);
        let records = chat.history.records();
        assert_eq!(records.len(), 3);
        assert_eq!(records[1].content, "visible answer");
        assert_eq!(records[2].content, "plain");
        assert_eq!(chat.turn_meta.len(), 3);
        assert_eq!(chat.turn_meta[0].reasoning, "");
        assert_eq!(chat.turn_meta[1].reasoning, "deep");
        assert_eq!(chat.turn_meta[2].reasoning, "");
    }

    #[test]
    fn streaming_preview_is_bounded_at_utf8_boundaries() {
        let mut preview = "old".to_owned();
        append_bounded_text(&mut preview, "éclair", 6);
        assert_eq!(preview, "clair");
        append_bounded_text(&mut preview, "ignored", 0);
        assert!(preview.is_empty());
    }

    #[test]
    fn scroll_animation_and_parameter_helpers_behave_consistently() {
        let mut chat = ChatState::new();
        chat.scroll_up(10);
        assert_eq!(chat.scroll_from_bottom, 10);
        chat.scroll_down(3);
        assert_eq!(chat.scroll_from_bottom, 7);
        chat.scroll_to_top();
        assert_eq!(chat.scroll_from_bottom, usize::MAX / 2);
        chat.scroll_to_bottom();
        assert_eq!(chat.scroll_from_bottom, 0);

        assert!(chat.is_animating(1));
        assert!(!chat.is_animating(16));
        chat.connection_pending = true;
        assert!(chat.is_animating(100));
        chat.connection_pending = false;
        chat.model_changed_tick = 100;
        assert!(chat.is_animating(115));
        assert!(!chat.is_animating(116));

        assert_eq!(chat.set_temperature(15.0), 10.0);
        assert_eq!(chat.adjust_temperature(-20.0), 0.0);
        assert_eq!(chat.set_max_tokens(50), 128);
        assert_eq!(chat.double_max_tokens(), 256);
        assert_eq!(chat.halve_max_tokens(), 128);
        assert!(chat.set_thinking(Some(true)));
        assert!(!chat.set_thinking(None));
        assert!(chat.toggle_show_reasoning());
    }
}
