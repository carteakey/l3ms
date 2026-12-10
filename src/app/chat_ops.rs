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
        self.status = "Chat response stopped".into();
        true
    }

    pub(crate) fn send_chat_message(&mut self) {
        #[cfg(target_os = "linux")]
        if self.direct_native_job.is_some() || self.direct_native_admission_closed {
            self.status = "A foreground native task is active or unconfirmed; resolve its outcome before sending Chat".into();
            return;
        }
        self.input_mode = InputMode::Normal;
        let prompt = self.chat_input.trim().to_owned();
        if prompt.is_empty() || self.chat_pending {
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
        self.chat_input.clear();
        self.chat_history.push("user", prompt);
        self.chat_streaming.clear();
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
                .stream_completion_cancellable(&request, &cancellation, |delta| {
                    sender
                        .send(BackgroundEvent::ChatDelta {
                            request_id,
                            delta: delta.to_owned(),
                        })
                        .is_ok()
                })
                .map_err(|error| format!("{error:#}"));
            let _ = sender.send(BackgroundEvent::ChatFinished { request_id, result });
        });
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
