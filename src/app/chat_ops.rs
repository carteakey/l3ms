//! Chat request and session method cluster, split from app.rs.

use super::*;

impl App {
    pub(crate) fn cancel_chat_request(&mut self) -> bool {
        if !self.chat_pending {
            return false;
        }
        if let Some(cancellation) = self.chat_stream_cancellation.take() {
            cancellation.store(true, Ordering::Release);
        }
        self.chat_stream_request_id = self.chat_stream_request_id.wrapping_add(1);
        self.chat_pending = false;
        self.chat_streaming.clear();
        self.chat_streaming_reasoning.clear();
        self.chat_pending_started = None;
        self.chat_pending_model = None;
        self.status = "Chat response stopped".into();
        true
    }

    pub(crate) fn handle_chat_paste(&mut self, text: &str) {
        if self.view == View::Chat && self.input_mode == InputMode::ChatMessage {
            self.chat_composer.insert_str(text);
        }
    }

    /// Rebuild `chat_turn_meta` 1:1 with history records, splitting
    /// inline think blocks out of assistant records into meta reasoning
    /// and leaving only the visible content in the record.
    pub(crate) fn rebuild_chat_turn_meta(&mut self) {
        let records = self.chat_history.records().to_vec();
        self.chat_history.clear();
        self.chat_turn_meta.clear();
        for message in records {
            if message.role == "assistant" {
                let (reasoning, visible) = split_think_blocks(&message.content);
                self.chat_history.push("assistant", visible);
                self.chat_turn_meta.push(OwnedChatTurnMeta {
                    reasoning,
                    ..OwnedChatTurnMeta::default()
                });
            } else {
                self.chat_history
                    .push(message.role.clone(), message.content.clone());
                self.chat_turn_meta.push(OwnedChatTurnMeta::default());
            }
        }
    }

    pub(crate) fn send_chat_message(&mut self) {
        #[cfg(target_os = "linux")]
        if self.direct_native_job.is_some() || self.direct_native_admission_closed {
            self.status = "A foreground native task is active or unconfirmed; resolve its outcome before sending Chat".into();
            return;
        }
        if self.chat_composer.text().trim().is_empty() || self.chat_pending {
            return;
        }
        let Some(client) = self.chat_client.clone() else {
            self.status = "Connect to a Chat endpoint before chatting".into();
            return;
        };
        let Some(model) = self.selected_chat_model() else {
            self.status = "Connect a Chat endpoint with at least one model".into();
            return;
        };
        let Some(prompt) = self.chat_composer.take_submission() else {
            return;
        };
        self.chat_history.push("user", prompt);
        self.chat_turn_meta.push(OwnedChatTurnMeta::default());
        self.chat_streaming.clear();
        self.chat_streaming_reasoning.clear();
        self.chat_pending_started = Some(Instant::now());
        self.chat_pending_model = Some(model.id.clone());
        self.chat_ttft = None;
        self.chat_stream_chunks = 0;
        self.chat_scroll_from_bottom = 0;
        self.chat_pending = true;
        self.chat_stream_request_id = self.chat_stream_request_id.wrapping_add(1);
        let request_id = self.chat_stream_request_id;
        let cancellation = Arc::new(AtomicBool::new(false));
        self.chat_stream_cancellation = Some(Arc::clone(&cancellation));
        self.status = format!("Waiting for {}…", model.id);
        let history = self.chat_history.request_messages();
        let system_prompt = self.chat_system_prompt.clone();
        let temperature = self.chat_temperature;
        let max_tokens = self.chat_max_tokens;
        let thinking = self.chat_thinking;
        let sender = self.sender.clone();
        thread::spawn(move || {
            let mut request = ChatRequest::new(model.id, history);
            request.system_prompt = system_prompt;
            request.temperature = temperature;
            request.max_tokens = max_tokens;
            request.thinking = thinking;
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

    pub(crate) fn execute_chat_slash_command(&mut self, command: ParsedSlashCommand) {
        match command {
            ParsedSlashCommand::Model(filter) => {
                self.chat_model_picker
                    .open_with(filter.as_deref().unwrap_or_default(), true);
                if self.chat_model_picker_options().is_empty() {
                    self.status = "No chat models yet · Ctrl+R refresh or Ctrl+G connect".into();
                }
            }
            ParsedSlashCommand::Think(value) => {
                self.chat_thinking = value.unwrap_or(!self.chat_thinking);
                self.status = format!(
                    "Thinking: {}",
                    if self.chat_thinking { "on" } else { "off" }
                );
            }
            ParsedSlashCommand::Temp(value) => match value {
                Some(value) => {
                    self.chat_temperature = value.clamp(0.0, 10.0);
                    self.status = format!("Temperature: {:.1}", self.chat_temperature);
                }
                None => {
                    self.status = format!("Temperature: {:.1}", self.chat_temperature);
                }
            },
            ParsedSlashCommand::MaxTokens(value) => match value {
                Some(value) => {
                    self.chat_max_tokens = value.clamp(128, 65_536);
                    self.status = format!("Max tokens: {}", self.chat_max_tokens);
                }
                None => {
                    self.status = format!("Max tokens: {}", self.chat_max_tokens);
                }
            },
            ParsedSlashCommand::SystemPrompt(value) => match value {
                Some(prompt) => {
                    self.chat_system_prompt = prompt;
                    self.status = "System prompt updated".into();
                }
                None => {
                    self.input_mode = InputMode::ChatSystemPrompt;
                    self.status = "Editing system prompt · Enter keeps it · Esc cancels".into();
                }
            },
            ParsedSlashCommand::Clear => {
                self.cancel_chat_request();
                self.chat_history.clear();
                self.chat_turn_meta.clear();
                self.chat_streaming.clear();
                self.chat_streaming_reasoning.clear();
                self.chat_pending_started = None;
                self.chat_pending_model = None;
                self.chat_ttft = None;
                self.chat_stream_chunks = 0;
                self.chat_scroll_from_bottom = 0;
                self.status = "Chat cleared".into();
            }
            ParsedSlashCommand::Save => self.save_chat_session(),
            ParsedSlashCommand::Sessions => self.open_chat_sessions(),
            ParsedSlashCommand::Prompts => self.open_chat_prompts(),
            ParsedSlashCommand::Connect(url) => {
                if let Some(url) = url {
                    self.chat_endpoint_draft = url;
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
        let current_id = self.selected_chat_model().map(|model| model.id);
        self.chat_picker_model_indices()
            .iter()
            .map(|&index| {
                let model = &self.chat_models[index];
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
        let return_to_composer = self.chat_model_picker.return_to_composer;
        self.chat_model_picker.close();
        if return_to_composer {
            self.input_mode = InputMode::ChatMessage;
        }
    }

    pub(crate) fn handle_chat_model_picker_key(&mut self, key: KeyEvent) {
        let control = key.modifiers.contains(KeyModifiers::CONTROL);
        let options = self.chat_model_picker_options();
        let filtered_len = self.chat_model_picker.filtered(&options).len();
        match key.code {
            KeyCode::Esc => self.close_chat_model_picker(),
            KeyCode::Up => self.chat_model_picker.move_selection(-1, filtered_len),
            KeyCode::Down | KeyCode::Tab => self.chat_model_picker.move_selection(1, filtered_len),
            KeyCode::BackTab => self.chat_model_picker.move_selection(-1, filtered_len),
            KeyCode::Enter => {
                if let Some(id) = self.chat_model_picker.selected_model_id(&options) {
                    if let Some(position) = self
                        .chat_picker_model_indices()
                        .iter()
                        .position(|&index| self.chat_models[index].id == id)
                    {
                        self.chat_model_state.select(Some(position));
                    }
                    self.chat_model_changed_tick = self.anim_tick;
                    self.status = format!("Chat model: {id}");
                }
                self.close_chat_model_picker();
            }
            KeyCode::Char('l') if control => {
                if let Some(id) = self.chat_model_picker.selected_model_id(&options) {
                    self.begin_model_action(id, true);
                }
            }
            KeyCode::Char('r') if control => self.refresh_chat_models(),
            KeyCode::Char('u') if control => self.chat_model_picker.clear_query(),
            KeyCode::Char('p' | 'k') if control => {
                self.chat_model_picker.move_selection(-1, filtered_len)
            }
            KeyCode::Char('n' | 'j') if control => {
                self.chat_model_picker.move_selection(1, filtered_len)
            }
            KeyCode::Backspace => {
                self.chat_model_picker.pop_char();
            }
            KeyCode::Char(character) if !control && !key.modifiers.contains(KeyModifiers::ALT) => {
                self.chat_model_picker.push_char(character);
            }
            _ => {}
        }
    }

    pub(crate) fn save_chat_session(&mut self) {
        if self.chat_pending {
            self.status = "Stop the active Chat response before saving".into();
            return;
        }
        if self.chat_history.is_empty() {
            self.status = "Nothing to save; chat is empty".into();
            return;
        }
        if self.chat_session_pending {
            self.status = "A chat session operation is already in progress".into();
            return;
        }
        self.chat_session_pending = true;
        self.status = "Saving chat session…".into();
        let history = self.chat_history.clone();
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
        if self.chat_pending {
            self.status = "Stop the active Chat response before loading a session".into();
            return;
        }
        self.show_chat_sessions = true;
        self.refresh_chat_sessions();
    }

    pub(crate) fn refresh_chat_sessions(&mut self) {
        if self.chat_session_pending {
            return;
        }
        self.chat_session_pending = true;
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
        if self.chat_pending {
            self.status = "Stop the active Chat response before loading a session".into();
            return;
        }
        if self.chat_session_pending {
            return;
        }
        let Some(index) = self.chat_sessions_state.selected() else {
            return;
        };
        let Some(file_name) = self
            .chat_sessions
            .get(index)
            .map(|session| session.file_name.clone())
        else {
            return;
        };
        self.chat_session_pending = true;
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
                self.show_chat_prompts = false;
                self.status = format!(
                    "No saved prompts; add Markdown files under {}",
                    prompts_path(&self.data_root).display()
                );
            }
            Ok(prompts) => {
                self.chat_prompts = prompts;
                self.chat_prompts_state.select(Some(0));
                self.show_chat_prompts = true;
                self.status = "Select a saved system prompt · Enter loads · Esc closes".into();
            }
            Err(error) => {
                self.show_chat_prompts = false;
                self.status = "Could not list saved prompts".into();
                self.push_log(format!("{error:#}"));
            }
        }
    }

    pub(crate) fn load_selected_chat_prompt(&mut self) {
        let Some(index) = self.chat_prompts_state.selected() else {
            return;
        };
        let Some(name) = self.chat_prompts.get(index).cloned() else {
            return;
        };
        match load_prompt(&self.data_root, &name) {
            Ok(prompt) => {
                self.chat_system_prompt = prompt.content;
                self.show_chat_prompts = false;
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
