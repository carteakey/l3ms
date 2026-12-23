//! Chat request and session method cluster, split from app.rs.

use super::*;

impl App {
    pub(crate) fn cancel_chat_request(&mut self) -> bool {
        if !self.chat.cancel_request() {
            return false;
        }
        self.status = "Chat response stopped".into();
        true
    }

    pub(crate) fn clear_chat_conversation(&mut self) {
        self.chat.clear_conversation();
        self.status = "Chat cleared".into();
    }

    pub(crate) fn handle_chat_paste(&mut self, text: &str) {
        if self.view == View::Chat && self.input_mode == InputMode::ChatMessage {
            self.chat.composer.insert_str(text);
        }
    }

    pub(crate) fn send_chat_message(&mut self) {
        #[cfg(target_os = "linux")]
        if self.direct_native_job.is_some() || self.direct_native_admission_closed {
            self.status = "A foreground native task is active or unconfirmed; resolve its outcome before sending Chat".into();
            return;
        }
        if self.chat.composer.text().trim().is_empty() || self.chat.pending {
            return;
        }
        let Some(client) = self.chat.client.clone() else {
            self.status = "Connect to a Chat endpoint before chatting".into();
            return;
        };
        let Some(model) = self.chat.selected_model() else {
            self.status = "Connect a Chat endpoint with at least one model".into();
            return;
        };
        let model_id = model.id;
        if let Some(resident) = self.model_chat_would_unload(&model_id) {
            if self.chat_swap_armed.take().as_deref() != Some(model_id.as_str()) {
                self.status =
                    format!("Sending unloads {resident} to load {model_id} · Enter again to send");
                self.chat_swap_armed = Some(model_id);
                return;
            }
        }
        let Some(prompt) = self.chat.composer.take_submission() else {
            return;
        };
        self.status = format!("Waiting for {model_id}…");
        let (request_id, cancellation, request) = self.chat.begin_request(model_id, prompt);
        let sender = self.sender.clone();
        thread::spawn(move || {
            let result = client
                .stream_completion_events(&request, &cancellation, |delta| {
                    let event = match delta {
                        ChatStreamDelta::Reasoning(text) => BackgroundEvent::ChatReasoningDelta {
                            request_id,
                            delta: text,
                        },
                        ChatStreamDelta::Content(text) => BackgroundEvent::ChatDelta {
                            request_id,
                            delta: text,
                        },
                    };
                    sender.send(event).is_ok()
                })
                .map_err(|error| format!("{error:#}"));
            let _ = sender.send(BackgroundEvent::ChatFinished { request_id, result });
        });
    }

    /// Chat talks to the router this app watches, not another server.
    pub(crate) fn chat_uses_router(&self) -> bool {
        let normal = |url: &str| crate::llama_swap::normalize_base_url(url).ok();
        normal(&self.chat.endpoint_draft) == normal(&crate::llama_swap::default_endpoint())
    }

    /// The loaded model a message to `model_id` would push out.
    pub(crate) fn model_chat_would_unload(&self, model_id: &str) -> Option<String> {
        if !self.chat_uses_router() || self.side_models.iter().any(|id| id == model_id) {
            return None;
        }
        self.main_model("loaded")
            .or_else(|| self.main_model("loading"))
            .map(|model| model.id.clone())
            .filter(|resident| resident != model_id)
    }

    pub(crate) fn execute_chat_slash_command(&mut self, command: ParsedSlashCommand) {
        match command {
            ParsedSlashCommand::Model(filter) => {
                self.chat
                    .model_picker
                    .open_with(filter.as_deref().unwrap_or_default(), true);
                if self.chat_model_picker_options().is_empty() {
                    self.status = "No chat models yet · Ctrl+R refresh or Ctrl+G connect".into();
                }
            }
            ParsedSlashCommand::Think(value) => {
                let thinking = self.chat.set_thinking(value);
                self.status = format!("Thinking: {}", if thinking { "on" } else { "off" });
            }
            ParsedSlashCommand::Temp(value) => {
                if let Some(value) = value {
                    self.chat.set_temperature(value);
                }
                self.status = format!("Temperature: {:.1}", self.chat.temperature);
            }
            ParsedSlashCommand::MaxTokens(value) => {
                if let Some(value) = value {
                    self.chat.set_max_tokens(value);
                }
                self.status = format!("Max tokens: {}", self.chat.max_tokens);
            }
            ParsedSlashCommand::SystemPrompt(value) => match value {
                Some(prompt) => {
                    self.chat.system_prompt = prompt;
                    self.status = "System prompt updated".into();
                }
                None => {
                    self.input_mode = InputMode::ChatSystemPrompt;
                    self.status = "Editing system prompt · Enter keeps it · Esc cancels".into();
                }
            },
            ParsedSlashCommand::Clear => self.clear_chat_conversation(),
            ParsedSlashCommand::Save => self.save_chat_session(),
            ParsedSlashCommand::Sessions => self.open_chat_sessions(),
            ParsedSlashCommand::Prompts => self.open_chat_prompts(),
            ParsedSlashCommand::Connect(url) => {
                if let Some(url) = url {
                    self.chat.endpoint_draft = url;
                }
                self.start_chat_connect();
            }
            ParsedSlashCommand::Detect => self.start_chat_detect(),
            ParsedSlashCommand::Overview => self.open_view(View::Overview),
            ParsedSlashCommand::Models => self.open_view(View::Model),
            ParsedSlashCommand::Jobs => self.open_view(View::Jobs),
            ParsedSlashCommand::Help => self.show_help = true,
        }
    }

    pub(crate) fn chat_model_picker_options(&self) -> Vec<ChatModelOption> {
        let current_id = self.chat.selected_model().map(|model| model.id);
        self.chat
            .picker_model_indices()
            .iter()
            .map(|&index| {
                let model = &self.chat.models[index];
                let title = self.stack_catalog.as_ref().and_then(|catalog| {
                    catalog
                        .list()
                        .iter()
                        .find(|profile| profile.key.profile_id.as_str() == model.id)
                        .map(|profile| profile.name.clone())
                });
                let tok_s = self
                    .bench_runs
                    .get(&model.id)
                    .and_then(|runs| runs.iter().rev().find_map(|run| run.tg_ts));
                ChatModelOption {
                    id: model.id.clone(),
                    state: model.state.clone(),
                    title,
                    tok_s,
                    is_current: current_id.as_deref() == Some(model.id.as_str()),
                }
            })
            .collect()
    }

    fn close_chat_model_picker(&mut self) {
        let return_to_composer = self.chat.model_picker.return_to_composer;
        self.chat.model_picker.close();
        if return_to_composer {
            self.input_mode = InputMode::ChatMessage;
        }
    }

    pub(crate) fn handle_chat_model_picker_key(&mut self, key: KeyEvent) {
        let control = key.modifiers.contains(KeyModifiers::CONTROL);
        let options = self.chat_model_picker_options();
        let filtered_len = self.chat.model_picker.filtered(&options).len();
        match key.code {
            KeyCode::Esc => self.close_chat_model_picker(),
            KeyCode::Up => self.chat.model_picker.move_selection(-1, filtered_len),
            KeyCode::Down | KeyCode::Tab => self.chat.model_picker.move_selection(1, filtered_len),
            KeyCode::BackTab => self.chat.model_picker.move_selection(-1, filtered_len),
            KeyCode::Enter => {
                if let Some(id) = self.chat.model_picker.selected_model_id(&options) {
                    self.chat.select_model_id(&id, self.anim_tick);
                    self.chat.model_changed_tick = self.anim_tick;
                    self.status = format!("Chat model: {id}");
                }
                self.close_chat_model_picker();
            }
            KeyCode::Char('l') if control => {
                if let Some(id) = self.chat.model_picker.selected_model_id(&options) {
                    self.begin_model_action(id, true);
                }
            }
            KeyCode::Char('r') if control => self.refresh_chat_models(),
            KeyCode::Char('u') if control => self.chat.model_picker.clear_query(),
            KeyCode::Char('p' | 'k') if control => {
                self.chat.model_picker.move_selection(-1, filtered_len)
            }
            KeyCode::Char('n' | 'j') if control => {
                self.chat.model_picker.move_selection(1, filtered_len)
            }
            KeyCode::Backspace => {
                self.chat.model_picker.pop_char();
            }
            KeyCode::Char(character) if !control && !key.modifiers.contains(KeyModifiers::ALT) => {
                self.chat.model_picker.push_char(character);
            }
            _ => {}
        }
    }

    pub(crate) fn save_chat_session(&mut self) {
        if self.chat.pending {
            self.status = "Stop the active Chat response before saving".into();
            return;
        }
        if self.chat.history.is_empty() {
            self.status = "Nothing to save; chat is empty".into();
            return;
        }
        if self.chat.session_pending {
            self.status = "A chat session operation is already in progress".into();
            return;
        }
        self.chat.session_pending = true;
        self.status = "Saving chat session…".into();
        let history = self.chat.history.clone();
        let data_root = self.data_root.clone();
        let sender = self.sender.clone();
        thread::spawn(move || {
            let result = history
                .save_in(&data_root)
                .map_err(|error| format!("{error:#}"));
            let _ = sender.send(BackgroundEvent::ChatSessionSaved(result));
        });
    }

    pub(crate) fn open_chat_sessions(&mut self) {
        if self.chat.pending {
            self.status = "Stop the active Chat response before loading a session".into();
            return;
        }
        self.chat.show_sessions = true;
        self.refresh_chat_sessions();
    }

    pub(crate) fn refresh_chat_sessions(&mut self) {
        if self.chat.session_pending {
            return;
        }
        self.chat.session_pending = true;
        self.status = "Loading chat sessions…".into();
        let data_root = self.data_root.clone();
        let sender = self.sender.clone();
        thread::spawn(move || {
            let result =
                ChatHistory::list_sessions_in(&data_root).map_err(|error| format!("{error:#}"));
            let _ = sender.send(BackgroundEvent::ChatSessionsListed(result));
        });
    }

    pub(crate) fn load_selected_chat_session(&mut self) {
        if self.chat.pending {
            self.status = "Stop the active Chat response before loading a session".into();
            return;
        }
        if self.chat.session_pending {
            return;
        }
        let Some(file_name) = self.chat.selected_session_file_name() else {
            return;
        };
        self.chat.session_pending = true;
        self.status = format!("Loading chat session {file_name}…");
        let data_root = self.data_root.clone();
        let sender = self.sender.clone();
        thread::spawn(move || {
            let result = ChatHistory::load_session_in(&data_root, file_name)
                .map_err(|error| format!("{error:#}"));
            let _ = sender.send(BackgroundEvent::ChatSessionLoaded(result));
        });
    }

    pub(crate) fn open_chat_prompts(&mut self) {
        match list_prompts(&self.data_root) {
            Ok(prompts) if prompts.is_empty() => {
                self.chat.show_prompts = false;
                self.status = format!(
                    "No saved prompts; add Markdown files under {}",
                    prompts_path(&self.data_root).display()
                );
            }
            Ok(prompts) => {
                self.chat.open_prompts_list(prompts);
                self.status = "Select a saved system prompt · Enter loads · Esc closes".into();
            }
            Err(error) => {
                self.chat.show_prompts = false;
                self.status = "Could not list saved prompts".into();
                self.push_log(format!("{error:#}"));
            }
        }
    }

    pub(crate) fn load_selected_chat_prompt(&mut self) {
        let Some(name) = self.chat.selected_prompt_name() else {
            return;
        };
        match load_prompt(&self.data_root, &name) {
            Ok(prompt) => {
                self.chat.system_prompt = prompt.content;
                self.chat.show_prompts = false;
                self.input_mode = InputMode::ChatSystemPrompt;
                self.status = format!("Loaded system prompt {name}; edit or press Enter to keep");
            }
            Err(error) => {
                self.status = format!("Could not load system prompt {name}");
                self.push_log(format!("{error:#}"));
            }
        }
    }
}
