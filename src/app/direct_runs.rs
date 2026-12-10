//! Direct-native task-form run method cluster, split from app.rs.

use super::*;

impl App {
    pub(crate) fn run_task_form(&mut self) {
        #[cfg(not(target_os = "linux"))]
        {
            self.status = "Direct native task execution is available on Linux only".into();
        }
        #[cfg(target_os = "linux")]
        {
            if self
                .task_form_editor
                .as_ref()
                .is_some_and(TaskFormEditor::is_direct_native)
            {
                self.run_direct_native();
                return;
            }
            self.status = "Only allowlisted direct native forms can run".into();
        }
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn run_direct_native(&mut self) {
        if self.chat_connection_pending
            || self.chat_pending
            || self.chat_stream_cancellation.is_some()
            || self.chat_session_pending
            || self.model_action_pending
        {
            self.status =
                "Wait for active Chat or model operations before starting foreground native work"
                    .into();
            return;
        }
        if self.direct_native_admission_closed {
            self.status = "Foreground native admission is closed after an unconfirmed completion; inspect Jobs and recover the backend before retrying".into();
            return;
        }
        if self.direct_native_job.is_some() {
            self.status = "A foreground native task is still running; press c to cancel and wait for its outcome".into();
            return;
        }
        let Some(catalog) = self.stack_catalog.as_ref() else {
            self.status =
                "Refresh the Stack Catalog before running a foreground native task".into();
            return;
        };
        let Some(editor) = self.task_form_editor.as_ref() else {
            self.status = "Native task form is not open".into();
            return;
        };
        if !editor.is_direct_native()
            || catalog.inspect(&editor.profile) != Some(&editor.profile_snapshot)
        {
            self.status = "Selected native profile changed; refresh and reopen the form".into();
            return;
        }
        let lane = editor.profile.lane;
        let profile_id = editor.profile.profile_id.as_str().to_owned();
        let draft = match editor.to_draft() {
            Ok(draft) => draft,
            Err(error) => {
                self.status = error.to_string();
                return;
            }
        };
        let catalog = catalog.clone();
        let (request, timeout) = match build_direct_native(&catalog, draft) {
            Ok(request) => request,
            Err(error) => {
                self.status = error.to_string();
                return;
            }
        };
        let task = request.task().to_owned();
        let comfy_request = is_direct_comfy_workflow_request(&catalog, &request);
        let hosted_jev_decision = lane == Lane::Decisions
            && catalog
                .inspect(request.profile())
                .is_some_and(is_hosted_direct_decision_profile);
        let llamacpp_decision = lane == Lane::Decisions
            && catalog
                .inspect(request.profile())
                .is_some_and(direct_run::is_llamacpp_decision_profile);
        let remote_decision = hosted_jev_decision || llamacpp_decision;
        let routed_audio = is_routed_speech_request(&catalog, &request);
        let requires_idle_gpu_window = !routed_audio
            && catalog
                .inspect(request.profile())
                .is_some_and(direct_run::requires_operator_gpu_window);
        let blender_headless = catalog
            .inspect(request.profile())
            .is_some_and(is_direct_blender_headless_profile);
        let script_media_request = is_direct_native_script_request(&catalog, &request);
        let task_label = if comfy_request {
            "Comfy workflow"
        } else if script_media_request {
            direct_script_media_task_label(&profile_id, &task)
        } else {
            direct_native_task_label(&task)
        };
        let language_adapter = if routed_audio {
            match self.prepare_direct_routed_speech_adapter(&catalog, &request) {
                Ok(adapter) => Some(adapter),
                Err(message) => {
                    self.status = message;
                    return;
                }
            }
        } else if task == "embeddings" {
            match self.prepare_direct_embedding_adapter(&catalog, &request) {
                Ok(adapter) => Some(adapter),
                Err(message) => {
                    self.status = message;
                    return;
                }
            }
        } else if llamacpp_decision {
            match self.prepare_direct_llamacpp_decision_adapter(&catalog, &request) {
                Ok(adapter) => Some(adapter),
                Err(message) => {
                    self.status = message;
                    return;
                }
            }
        } else {
            None
        };
        let comfy_adapter = if comfy_request {
            match self.prepare_direct_comfy_adapter(&catalog, &request) {
                Ok(adapter) => Some(adapter),
                Err(message) => {
                    self.status = message.into();
                    return;
                }
            }
        } else {
            None
        };
        let cancellation = Arc::new(AtomicBool::new(false));
        let native_id = if comfy_request {
            let cancellation_view = DirectNativeCancellation(cancellation.clone());
            let candidate_context =
                OperationContext::new(Instant::now() + timeout, &cancellation_view);
            match crate::control::comfy::fresh_comfy_candidate(&candidate_context) {
                Ok(native_id) => Some(native_id),
                Err(_) => {
                    self.status =
                        "Could not generate a fresh Comfy job ID; nothing was started".into();
                    return;
                }
            }
        } else {
            None
        };

        // History remains metadata-only: only a native Comfy job ID is added
        // as request_id; no workflow graph, prompt, command, or native result
        // is persisted. Output references are added only after validation.
        let toolkit = match lane {
            Lane::Language => "l3ms",
            Lane::Decisions => "l3ds",
            Lane::Media => "l2m2",
        };
        let job_id = match self.job_history.begin_cross_toolkit(CrossToolkitJobStart {
            toolkit: toolkit.into(),
            profile: Some(profile_id.clone()),
            task: Some(task.clone()),
            request_id: native_id.clone(),
        }) {
            Ok(job_id) => job_id,
            Err(_) => {
                self.status = "Could not create safe foreground native job history".into();
                return;
            }
        };
        self.jobs_state.select(Some(0));
        if self
            .job_history
            .update_cross_toolkit(
                job_id,
                CrossToolkitJobUpdate {
                    result_state: Some("running".into()),
                    ..CrossToolkitJobUpdate::default()
                },
            )
            .is_err()
        {
            self.finish_direct_native_history(job_id, "failed", None);
            self.status = "Could not mark foreground native task as running".into();
            return;
        }
        if self.job_history.persist_in(&self.data_root).is_err() {
            let _ = self.job_history.update_cross_toolkit(
                job_id,
                CrossToolkitJobUpdate {
                    result_state: Some("failed".into()),
                    ..CrossToolkitJobUpdate::default()
                },
            );
            self.status =
                "Safe foreground native job history could not be saved; nothing was started".into();
            return;
        }

        let output_directory = if is_direct_breeze_speech_request(&request)
            || script_media_request
            || comfy_request
        {
            match create_private_direct_output_directory(
                &self.data_root,
                job_id,
                if comfy_request {
                    "comfy-job"
                } else if script_media_request {
                    if blender_headless {
                        "blender-job"
                    } else {
                        "cuda-script-job"
                    }
                } else {
                    "cpu-job"
                },
            ) {
                Ok(directory) => Some(directory),
                Err(()) => {
                    self.finish_direct_native_history(job_id, "failed", None);
                    self.status = "Could not allocate a fresh private native output directory; nothing was started".into();
                    return;
                }
            }
        } else {
            None
        };

        let worker_cancellation = cancellation.clone();
        let (sender, receiver) = mpsc::sync_channel(1);
        let deadline = Instant::now() + timeout;
        let worker_task = task.clone();
        let worker_comfy = comfy_adapter;
        let worker_native_id = native_id.clone();
        let worker = match thread::Builder::new()
            .name(format!("l3ms-native-{toolkit}-{job_id}"))
            .spawn(move || {
                let cancellation = DirectNativeCancellation(worker_cancellation);
                let context = OperationContext::new(deadline, &cancellation);
                let connection = match (
                    worker_comfy.as_ref(),
                    worker_native_id.as_deref(),
                    language_adapter.as_ref(),
                ) {
                    (Some(adapter), Some(native_id), _) => {
                        Some(direct_run::DirectConnection::Comfy { adapter, native_id })
                    }
                    (None, _, Some(adapter)) => {
                        Some(direct_run::DirectConnection::Language(adapter))
                    }
                    _ => None,
                };
                let outcome = direct_run::run_native_in_operator_window(
                    &catalog,
                    &request,
                    output_directory.as_deref(),
                    connection,
                    &context,
                );
                let _ = sender.send(DirectNativeCompletion { job_id, outcome });
            }) {
            Ok(worker) => worker,
            Err(_) => {
                self.finish_direct_native_history(job_id, "failed", None);
                self.direct_native_summary = Some(DirectNativeSummary {
                    job_id,
                    lane,
                    profile_id,
                    task,
                    requires_idle_gpu_window,
                    native_id,
                    state: DirectNativeState::Failed,
                    result: None,
                });
                self.status = "Could not start the foreground native task worker".into();
                return;
            }
        };

        self.direct_native_summary = Some(DirectNativeSummary {
            job_id,
            lane,
            profile_id: profile_id.clone(),
            task: worker_task.clone(),
            requires_idle_gpu_window,
            native_id: native_id.clone(),
            state: DirectNativeState::Running,
            result: None,
        });
        self.direct_native_job = Some(DirectNativeJob {
            job_id,
            cancellation,
            receiver,
            worker,
        });
        self.task_form_editor = None;
        self.input_mode = InputMode::Normal;
        self.status = if native_id.is_some() {
            format!(
                "{task_label} #{job_id} · Comfy ID {} saved before dispatch · press c to cancel and wait for terminal state",
                native_id.as_deref().unwrap_or_default()
            )
        } else if requires_idle_gpu_window {
            format!(
                "{task_label} #{job_id} running · GPU release is checked after runner cleanup; press c to cancel"
            )
        } else if lane == Lane::Language || remote_decision {
            format!(
                "{task_label} #{job_id} running · press c to cancel; remote completion may be uncertain"
            )
        } else if lane == Lane::Decisions {
            format!(
                "{task_label} #{job_id} running · press c to cancel and wait for the confirmed decision outcome"
            )
        } else {
            format!("{task_label} #{job_id} running · press c to cancel")
        };
        self.push_log(format!("{task_label} #{job_id} started"));
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn prepare_direct_embedding_adapter(
        &self,
        catalog: &Catalog,
        request: &crate::control::requests::InferenceRequest,
    ) -> Result<LanguageAdapter, String> {
        if request.lane() != Lane::Language || request.task() != "embeddings" {
            return Err("Direct language work is limited to the declared embeddings task".into());
        }
        let route = resolve_profile_route(catalog, request.profile())
            .map_err(|_| "The selected embeddings route could not be revalidated".to_owned())?;
        let NativeRoute::LlamaSwapModel { model_id, .. } = route.native_route else {
            return Err("The selected embeddings task has no native llama-swap model route".into());
        };
        self.prepare_confirmed_chat_adapter(Some(model_id.as_str()), "embeddings")
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn prepare_direct_llamacpp_decision_adapter(
        &self,
        catalog: &Catalog,
        request: &crate::control::requests::InferenceRequest,
    ) -> Result<LanguageAdapter, String> {
        if request.lane() != Lane::Decisions
            || request.task() != "decision"
            || !catalog
                .inspect(request.profile())
                .is_some_and(direct_run::is_llamacpp_decision_profile)
        {
            return Err(
                "Direct HTTP work is limited to the declared llama.cpp decision task".into(),
            );
        }
        let route = resolve_profile_route(catalog, request.profile()).map_err(|_| {
            "The selected llama.cpp decision route could not be revalidated".to_owned()
        })?;
        let NativeRoute::DecisionRunner { model, .. } = route.native_route else {
            return Err("The selected llama.cpp decision task has no router model ID".into());
        };
        self.prepare_confirmed_chat_adapter(Some(&model), "decision")
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn prepare_direct_routed_speech_adapter(
        &self,
        catalog: &Catalog,
        request: &crate::control::requests::InferenceRequest,
    ) -> Result<LanguageAdapter, String> {
        if !is_routed_speech_request(catalog, request) {
            return Err("Routed audio requires a declared audio.cpp audio task".into());
        }
        self.prepare_confirmed_chat_adapter(None, "speech")
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn prepare_confirmed_chat_adapter(
        &self,
        model_id: Option<&str>,
        task_label: &str,
    ) -> Result<LanguageAdapter, String> {
        if self.chat_connection_pending
            || self.chat_pending
            || self.chat_stream_cancellation.is_some()
            || self.chat_session_pending
        {
            return Err(format!(
                "Wait for the current Chat connection, response, or session action before running {task_label}"
            ));
        }
        if self.model_action_pending {
            return Err(format!(
                "Wait for the active model action to finish before running {task_label}"
            ));
        }
        let client = self
            .chat_client
            .as_ref()
            .ok_or_else(|| format!("Connect Chat before running native {task_label}"))?;
        if self.chat_endpoint_committed.as_deref() != Some(client.base_url()) {
            return Err(format!(
                "The current Chat endpoint is not a confirmed connection; reconnect before running {task_label}"
            ));
        }
        // Reserved engine routes (for example audiocpp_auto) are not Chat models.
        if let Some(model_id) = model_id {
            let Some(model) = self.chat_models.iter().find(|model| model.id == model_id) else {
                return Err(format!(
                    "The exact {task_label} route model is not advertised by the connected Chat endpoint; refresh Chat models"
                ));
            };
            if model.disabled {
                return Err(format!(
                    "The exact {task_label} route model is disabled in Chat"
                ));
            }
        }
        client.embedding_adapter().map_err(|_| {
            format!("Could not configure the confirmed Chat endpoint for {task_label}")
        })
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn prepare_direct_comfy_adapter(
        &self,
        catalog: &Catalog,
        request: &crate::control::requests::InferenceRequest,
    ) -> Result<ComfyAdapter, &'static str> {
        if !is_direct_comfy_workflow_request(catalog, request) {
            return Err("Direct Comfy work requires a declared ComfyUI workflow task");
        }
        if self.chat_connection_pending
            || self.chat_pending
            || self.chat_stream_cancellation.is_some()
            || self.chat_session_pending
            || self.model_action_pending
        {
            return Err("Wait for active Chat or model operations before running a Comfy workflow");
        }
        if env::var("L3MS_COMFY_SCOPED_JOBS").as_deref() != Ok("1") {
            return Err(
                "Set L3MS_COMFY_SCOPED_JOBS=1 only after confirming canonical Comfy job IDs and atomic scoped cancellation",
            );
        }
        let endpoint = match env::var("L3MS_COMFY_URL") {
            Ok(endpoint) => endpoint,
            Err(env::VarError::NotUnicode(_)) => {
                return Err("The configured Comfy endpoint is invalid");
            }
            Err(env::VarError::NotPresent) => match env::var("L2M2_COMFY_URL") {
                Ok(endpoint) => endpoint,
                Err(env::VarError::NotPresent) => {
                    let client = self
                        .chat_client
                        .as_ref()
                        .ok_or("Connect Chat before running a routed Comfy workflow")?;
                    if self.chat_endpoint_committed.as_deref() != Some(client.base_url()) {
                        return Err("Reconnect Chat to confirm the Comfy router endpoint");
                    }
                    return client
                        .comfy_adapter()
                        .map_err(|_| "The confirmed Comfy router connection is invalid");
                }
                Err(env::VarError::NotUnicode(_)) => {
                    return Err("The configured Comfy endpoint is invalid");
                }
            },
        };
        let api_key = match env::var("L3MS_COMFY_API_KEY") {
            Ok(api_key) => Some(api_key),
            Err(env::VarError::NotPresent) => None,
            Err(env::VarError::NotUnicode(_)) => {
                return Err("The configured Comfy API key is invalid");
            }
        };
        ComfyAdapter::new(
            &endpoint,
            api_key.as_deref(),
            ComfyContract::CanonicalIdsAndAtomicScopedCancellation,
        )
        .map_err(|_| "The configured Comfy endpoint or API key is invalid")
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn begin_direct_native_cancel(&mut self) -> bool {
        let Some(job) = self.direct_native_job.as_ref() else {
            return false;
        };
        job.cancellation.store(true, Ordering::Release);
        if let Some(summary) = self
            .direct_native_summary
            .as_mut()
            .filter(|summary| summary.job_id == job.job_id)
        {
            summary.state = DirectNativeState::CancelRequested;
        }
        let label = self
            .direct_native_summary
            .as_ref()
            .filter(|summary| summary.job_id == job.job_id)
            .map_or("foreground native task", direct_native_summary_label);
        self.status = format!(
            "{label} #{} cancellation requested · waiting for operation outcome",
            job.job_id
        );
        true
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn finish_direct_native_history(
        &mut self,
        job_id: u64,
        result_state: &str,
        artifact_refs: Option<Vec<String>>,
    ) {
        let updated = self
            .job_history
            .update_cross_toolkit(
                job_id,
                CrossToolkitJobUpdate {
                    result_state: Some(result_state.to_owned()),
                    artifact_refs,
                    ..CrossToolkitJobUpdate::default()
                },
            )
            .is_ok();
        if updated {
            self.persist_jobs("foreground native task finish");
        } else {
            self.push_log("Foreground native job history update failed");
        }
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn apply_direct_native_completion(
        &mut self,
        expected_job_id: u64,
        completion: Option<DirectNativeCompletion>,
    ) {
        if self
            .direct_native_summary
            .as_ref()
            .is_none_or(|summary| summary.job_id != expected_job_id)
        {
            return;
        }
        let Some(completion) = completion.filter(|completion| completion.job_id == expected_job_id)
        else {
            self.direct_native_admission_closed = true;
            if let Some(summary) = self.direct_native_summary.as_mut() {
                summary.state = DirectNativeState::Interrupted;
            }
            self.finish_direct_native_history(expected_job_id, "interrupted", None);
            let label = self
                .direct_native_summary
                .as_ref()
                .map_or("foreground native task", direct_native_summary_label);
            let requires_idle_gpu_window = self
                .direct_native_summary
                .as_ref()
                .is_some_and(|summary| summary.requires_idle_gpu_window);
            self.status = if requires_idle_gpu_window {
                format!(
                    "{label} #{expected_job_id} interrupted without a confirmed worker result; shared GPU idle is unconfirmed, keep other clients quiesced and verify before retrying"
                )
            } else {
                format!(
                    "{label} #{expected_job_id} interrupted without a confirmed worker result; inspect Jobs and verify the backend before retrying"
                )
            };
            return;
        };

        match completion.outcome {
            Ok(result) if self.direct_native_result_matches_task(expected_job_id, &result) => {
                let artifact_refs = direct_native_artifact_refs(&self.data_root, &result);
                let latency = direct_native_latency(&result);
                self.finish_direct_native_history(expected_job_id, "succeeded", artifact_refs);
                if let Some(summary) = self
                    .direct_native_summary
                    .as_mut()
                    .filter(|summary| summary.job_id == expected_job_id)
                {
                    summary.state = DirectNativeState::Succeeded;
                    summary.result = Some(result);
                }
                let label = self
                    .direct_native_summary
                    .as_ref()
                    .map_or("foreground native task", direct_native_summary_label);
                let latency = latency.map_or_else(String::new, |latency| {
                    format!(" · native latency {:.2} ms", latency.as_secs_f64() * 1000.0)
                });
                self.status = format!("{label} #{expected_job_id} succeeded{latency}");
                self.push_log(format!("{label} #{expected_job_id} completed"));
            }
            Ok(_) => {
                self.finish_direct_native_history(expected_job_id, "failed", None);
                if let Some(summary) = self
                    .direct_native_summary
                    .as_mut()
                    .filter(|summary| summary.job_id == expected_job_id)
                {
                    summary.state = DirectNativeState::Failed;
                    summary.result = None;
                }
                self.status = format!(
                    "Foreground native job #{expected_job_id} returned an unexpected result lane"
                );
            }
            Err(error) if error.blocks_following_work() => {
                self.direct_native_admission_closed = true;
                self.finish_direct_native_history(expected_job_id, "interrupted", None);
                if let Some(summary) = self.direct_native_summary.as_mut() {
                    summary.state = DirectNativeState::Interrupted;
                }
                let label = self
                    .direct_native_summary
                    .as_ref()
                    .map_or("foreground native task", direct_native_summary_label);
                let remote = error.is_remote();
                let requires_idle_gpu_window = self
                    .direct_native_summary
                    .as_ref()
                    .is_some_and(|summary| summary.requires_idle_gpu_window);
                self.status = if remote {
                    format!(
                        "{label} #{expected_job_id} interrupted: {error}; foreground admission is closed; verify the endpoint before retrying"
                    )
                } else if requires_idle_gpu_window {
                    format!(
                        "{label} #{expected_job_id} interrupted: {error}; foreground admission is closed, keep other clients quiesced and verify the shared GPU is idle before retrying"
                    )
                } else {
                    format!(
                        "{label} #{expected_job_id} interrupted: {error}; inspect Jobs and recover the runner before retrying"
                    )
                };
                self.push_log(if remote {
                    format!("{label} #{expected_job_id} remote completion unconfirmed")
                } else {
                    format!("{label} #{expected_job_id} requires runner recovery")
                });
            }
            Err(error) if error.remote_terminal_confirmed() => {
                let cancellation_confirmed = error.cancellation_confirmed();
                let result_state = if cancellation_confirmed {
                    "cancelled"
                } else {
                    "failed"
                };
                self.finish_direct_native_history(expected_job_id, result_state, None);
                if let Some(summary) = self.direct_native_summary.as_mut() {
                    summary.state = if cancellation_confirmed {
                        DirectNativeState::Cancelled
                    } else {
                        DirectNativeState::Failed
                    };
                }
                let label = self
                    .direct_native_summary
                    .as_ref()
                    .map_or("foreground native task", direct_native_summary_label);
                self.status = if cancellation_confirmed {
                    format!(
                        "{label} #{expected_job_id} cancelled · remote terminal cancellation confirmed"
                    )
                } else {
                    format!(
                        "{label} #{expected_job_id} reached a terminal remote state, but cancellation was not confirmed; no result was retained"
                    )
                };
                self.push_log(if cancellation_confirmed {
                    format!("{label} #{expected_job_id} cancelled")
                } else {
                    format!("{label} #{expected_job_id} reached a terminal remote state")
                });
            }
            Err(error) if error.cancellation_confirmed() => {
                self.finish_direct_native_history(expected_job_id, "cancelled", None);
                if let Some(summary) = self.direct_native_summary.as_mut() {
                    summary.state = DirectNativeState::Cancelled;
                }
                let label = self
                    .direct_native_summary
                    .as_ref()
                    .map_or("foreground native task", direct_native_summary_label);
                let remote = error.is_remote();
                self.status = if remote {
                    let backend = if self
                        .direct_native_summary
                        .as_ref()
                        .is_some_and(|summary| summary.native_id.is_some())
                    {
                        "Comfy"
                    } else {
                        "remote"
                    };
                    format!("{label} #{expected_job_id} cancelled before {backend} dispatch")
                } else if self
                    .direct_native_summary
                    .as_ref()
                    .is_some_and(|summary| summary.requires_idle_gpu_window)
                {
                    format!(
                        "{label} #{expected_job_id} cancelled · runner cleanup and shared GPU idle verification confirmed"
                    )
                } else {
                    format!(
                        "{label} #{expected_job_id} cancelled · owned process cleanup confirmed"
                    )
                };
                self.push_log(format!("{label} #{expected_job_id} cancelled"));
            }
            Err(error) => {
                self.finish_direct_native_history(expected_job_id, "failed", None);
                if let Some(summary) = self.direct_native_summary.as_mut() {
                    summary.state = DirectNativeState::Failed;
                }
                let label = self
                    .direct_native_summary
                    .as_ref()
                    .map_or("foreground native task", direct_native_summary_label);
                self.status = format!("{label} #{expected_job_id} failed: {error}");
                self.push_log(format!("{label} #{expected_job_id} failed: {error}"));
            }
        }
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn direct_native_result_matches_task(
        &self,
        job_id: u64,
        result: &DirectRunResult,
    ) -> bool {
        self.direct_native_summary
            .as_ref()
            .filter(|summary| summary.job_id == job_id)
            .is_some_and(|summary| match (summary.task.as_str(), result) {
                ("decision", DirectRunResult::Decision(native)) => {
                    summary.lane == Lane::Decisions
                        && matches!(
                            &native.result,
                            crate::control::requests::InferenceResult::Decision { .. }
                        )
                }
                ("tts", DirectRunResult::Speech(native)) => {
                    matches!(native.mode(), SpeechMode::Standard | SpeechMode::Streaming)
                        && summary.lane == Lane::Media
                        && is_direct_breeze_profile_id(&summary.profile_id)
                }
                ("clon", DirectRunResult::Speech(native)) => {
                    native.mode() == SpeechMode::VoiceClone
                        && summary.lane == Lane::Media
                        && is_direct_breeze_profile_id(&summary.profile_id)
                }
                ("design", DirectRunResult::Speech(native)) => {
                    native.mode() == SpeechMode::VoiceDesign
                        && summary.lane == Lane::Media
                        && is_direct_breeze_profile_id(&summary.profile_id)
                }
                (_, DirectRunResult::ScriptMedia(native)) => {
                    summary.lane == Lane::Media
                        && self.stack_catalog.as_ref().is_some_and(|catalog| {
                            catalog.list().iter().any(|profile| {
                                let blender = is_direct_blender_headless_profile(profile);
                                profile.key.lane == Lane::Media
                                    && profile.key.profile_id.as_str() == summary.profile_id
                                    && blender
                                    && profile
                                        .tasks
                                        .iter()
                                        .any(|task| task.as_str() == summary.task)
                                    && is_direct_script_media_task(
                                        &summary.profile_id,
                                        &summary.task,
                                    )
                                    && (!native.artifacts().is_empty()
                                        || (blender && summary.task == "3d"))
                            })
                        })
                }
                ("embeddings", DirectRunResult::Embeddings(_)) => summary.lane == Lane::Language,
                (_, DirectRunResult::Comfy(native)) => {
                    summary.lane == Lane::Media
                        && summary.native_id.as_deref() == Some(native.native_id.as_str())
                        && self.stack_catalog.as_ref().is_some_and(|catalog| {
                            catalog.list().iter().any(|profile| {
                                profile.key.lane == Lane::Media
                                    && profile.key.profile_id.as_str() == summary.profile_id
                                    && is_direct_comfy_workflow_profile(profile)
                                    && profile
                                        .tasks
                                        .iter()
                                        .any(|task| task.as_str() == summary.task)
                            })
                        })
                }
                _ => false,
            })
    }

    #[cfg(target_os = "linux")]
    pub(crate) fn drain_direct_native_result(&mut self) {
        let Some(job) = self.direct_native_job.as_ref() else {
            return;
        };
        let job_id = job.job_id;
        match job.receiver.try_recv() {
            Ok(completion) => {
                let Some(job) = self.direct_native_job.take() else {
                    return;
                };
                if job.job_id != completion.job_id {
                    self.direct_native_job = Some(job);
                    return;
                }
                if job.worker.join().is_err() {
                    self.apply_direct_native_completion(job_id, None);
                } else {
                    self.apply_direct_native_completion(job_id, Some(completion));
                }
            }
            Err(mpsc::TryRecvError::Disconnected) if job.worker.is_finished() => {
                let Some(job) = self.direct_native_job.take() else {
                    return;
                };
                let _ = job.worker.join();
                self.apply_direct_native_completion(job_id, None);
            }
            Err(mpsc::TryRecvError::Empty | mpsc::TryRecvError::Disconnected) => {}
        }
    }
}
