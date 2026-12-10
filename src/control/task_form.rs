//! Typed, in-memory construction for lane-native requests.
//!
//! A draft names its catalog profile and declared task explicitly. Its fields
//! stay native to the selected lane; this module supplies no generic prompt,
//! model default, runtime start, artifact access, or persistence.

use std::fmt;
use std::io::{self, Write};
use std::path::PathBuf;
use std::time::Duration;

use serde::Serialize;
use serde_json::{Map, Value};

use super::catalog::{Catalog, CatalogProfile, Lane, ProfileKey, Task};
use super::native_commands::{is_supported_cpu_breeze_speech, CPU_BREEZE_PROFILE_ID};
use super::requests::{validate_decision_images, InferenceRequest, SpeechInput, SpeechMode};

#[cfg(target_os = "linux")]
use super::direct_run::{
    is_direct_blender_headless_profile, is_direct_breeze_speech_profile,
    is_direct_comfy_workflow_profile, is_direct_cuda_h3_profile, is_direct_cuda_music_profile,
    is_direct_native_decision_profile,
};
#[cfg(not(target_os = "linux"))]
use crate::app::{
    is_direct_blender_headless_profile, is_direct_breeze_speech_profile, is_direct_cuda_h3_profile,
    is_direct_cuda_music_profile, is_direct_native_decision_profile,
};

use anyhow::Result;

const MAX_DIRECT_TIMEOUT_MS: u64 = 24 * 60 * 60 * 1000;
/// Maximum UTF-8 bytes accepted into one editable native field.
pub const MAX_TASK_FORM_FIELD_BYTES: usize = 512 * 1024;
/// Maximum aggregate serialized size accepted by native task forms.
pub const MAX_TASK_FORM_TOTAL_BYTES: usize = 900 * 1024;

/// Lane-native keyboard fields. Script arguments are already-separated argv
/// items: they are never parsed as a shell command or split on whitespace.
pub enum TaskFields {
    LanguageEmbeddings {
        input: Vec<String>,
    },
    MediaWorkflow {
        graph: Value,
    },
    MediaScript {
        args: Vec<String>,
    },
    Speech {
        text: String,
        mode: SpeechMode,
        instruction: Option<String>,
        voice_reference: Option<String>,
        reference_text: Option<String>,
    },
    Decisions {
        state: Value,
        questions: Map<String, Value>,
        images: Vec<String>,
    },
}

/// An owned, immutable draft with every routing/control choice explicit.
/// Debug intentionally excludes caller IDs and every native field body.
pub struct TaskFormDraft {
    selected_profile: ProfileKey,
    declared_task: Task,
    timeout_ms: u64,
    fields: TaskFields,
}

impl TaskFormDraft {
    pub fn new(
        selected_profile: ProfileKey,
        declared_task: Task,
        timeout_ms: u64,
        fields: TaskFields,
    ) -> Self {
        Self {
            selected_profile,
            declared_task,
            timeout_ms,
            fields,
        }
    }
}

impl fmt::Debug for TaskFormDraft {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str("TaskFormDraft(<redacted>)")
    }
}

/// Fixed, payload-free validation outcomes for task-form construction.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum TaskFormError {
    InvalidRequest,
    CatalogUnavailable,
    ProfileTaskMismatch,
    InvalidNativeFields,
    FrameTooLarge,
}

impl fmt::Display for TaskFormError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            Self::InvalidRequest => "task form request or timeout is invalid",
            Self::CatalogUnavailable => "the selected catalog could not be refreshed",
            Self::ProfileTaskMismatch => {
                "selected profile or declared task does not match the refreshed catalog"
            }
            Self::InvalidNativeFields => "native task fields are invalid for the selected profile",
            Self::FrameTooLarge => "native request exceeds the bounded input limit",
        })
    }
}

impl std::error::Error for TaskFormError {}

/// Build a typed request for the supported direct-native execution slice.
///
/// Decision fields and supported speech stay typed in memory; this function
/// constructs no wire envelope or output-directory path.
pub fn build_direct_native(
    catalog: &Catalog,
    draft: TaskFormDraft,
) -> Result<(InferenceRequest, Duration), TaskFormError> {
    let TaskFormDraft {
        selected_profile,
        declared_task,
        timeout_ms,
        fields,
    } = draft;

    if timeout_ms == 0 || timeout_ms > MAX_DIRECT_TIMEOUT_MS {
        return Err(TaskFormError::InvalidRequest);
    }
    let request = match fields {
        TaskFields::Decisions {
            state,
            questions,
            images,
        } => {
            if selected_profile.lane != Lane::Decisions || declared_task.as_str() != "decision" {
                return Err(TaskFormError::ProfileTaskMismatch);
            }
            preflight_direct_decision_fields(&state, &questions, &images)?;
            InferenceRequest::Decision {
                profile: selected_profile.clone(),
                state,
                questions,
                images,
            }
        }
        TaskFields::LanguageEmbeddings { input } => {
            if selected_profile.lane != Lane::Language || declared_task.as_str() != "embeddings" {
                return Err(TaskFormError::ProfileTaskMismatch);
            }
            preflight_direct_embedding_fields(&input)?;
            InferenceRequest::Embeddings {
                profile: selected_profile.clone(),
                input,
            }
        }
        TaskFields::MediaWorkflow { graph } => {
            let Some(profile) = catalog.inspect(&selected_profile) else {
                return Err(TaskFormError::ProfileTaskMismatch);
            };
            if selected_profile.lane != Lane::Media
                || profile.runtime.lane != Lane::Media
                || profile.runtime.as_str() != "ComfyUI"
                || !matches!(declared_task.as_str(), "image" | "video" | "music")
            {
                return Err(TaskFormError::ProfileTaskMismatch);
            }
            if graph.as_object().is_none_or(|object| object.is_empty()) {
                return Err(TaskFormError::InvalidNativeFields);
            }
            preflight_direct_workflow_fields(&graph)?;
            InferenceRequest::Media {
                profile: selected_profile.clone(),
                input: super::requests::MediaInput::Workflow {
                    task: declared_task.clone(),
                    graph,
                },
            }
        }
        TaskFields::MediaScript { args } => {
            let supported = catalog.inspect(&selected_profile).is_some_and(|profile| {
                selected_profile.lane == Lane::Media
                    && if selected_profile.profile_id.as_str() == "blender-3d" {
                        profile.runtime.as_str() == "Blender 5.2 / blender-mcp"
                            && profile.device.is_none()
                    } else {
                        profile.runtime.as_str() == "audio.cpp"
                            && profile.device.as_ref() == Some(&super::catalog::Device::Cuda)
                    }
            });
            let accepted_args = match selected_profile.profile_id.as_str() {
                "heartmula-music" if declared_task.as_str() == "music" => {
                    super::native_commands::is_supported_heartmula_args(&args)
                }
                "minimax-h3" => {
                    super::native_commands::is_supported_h3_args(&args, declared_task.as_str())
                }
                "blender-3d" => {
                    super::native_commands::is_supported_blender_args(&args, declared_task.as_str())
                }
                _ => false,
            };
            if !supported || !accepted_args {
                return Err(TaskFormError::InvalidNativeFields);
            }
            if bounded_json_len(&args)? > MAX_TASK_FORM_FIELD_BYTES {
                return Err(TaskFormError::FrameTooLarge);
            }
            InferenceRequest::Media {
                profile: selected_profile.clone(),
                input: super::requests::MediaInput::Script {
                    task: declared_task.clone(),
                    args,
                },
            }
        }
        TaskFields::Speech {
            text,
            mode,
            instruction,
            voice_reference,
            reference_text,
        } => {
            let supported_speech_profile =
                catalog.inspect(&selected_profile).is_some_and(|profile| {
                    selected_profile.lane == Lane::Media
                        && profile.runtime.as_str() == "audio.cpp"
                        && matches!(
                            (
                                selected_profile.profile_id.as_str(),
                                profile.device.as_ref()
                            ),
                            (CPU_BREEZE_PROFILE_ID, Some(super::catalog::Device::Cpu))
                                | ("breeze-tts-2", Some(super::catalog::Device::Cuda))
                        )
                });
            if !supported_speech_profile {
                return Err(TaskFormError::ProfileTaskMismatch);
            }
            preflight_direct_speech_fields(&text, &instruction, &voice_reference, &reference_text)?;
            let request = InferenceRequest::Media {
                profile: selected_profile.clone(),
                input: super::requests::MediaInput::Speech(SpeechInput {
                    text,
                    mode,
                    instruction,
                    voice_reference: voice_reference.map(PathBuf::from),
                    reference_text,
                }),
            };
            if request.task() != declared_task.as_str() {
                return Err(TaskFormError::ProfileTaskMismatch);
            }
            let InferenceRequest::Media {
                input: super::requests::MediaInput::Speech(input),
                ..
            } = &request
            else {
                unreachable!("speech fields construct a speech request")
            };
            if !is_supported_cpu_breeze_speech(input) {
                return Err(TaskFormError::InvalidNativeFields);
            }
            request
        }
    };

    let refreshed = catalog
        .refresh()
        .map_err(|_| TaskFormError::CatalogUnavailable)?;
    let original_profile = catalog
        .inspect(&selected_profile)
        .ok_or(TaskFormError::ProfileTaskMismatch)?;
    let refreshed_profile = refreshed
        .inspect(&selected_profile)
        .ok_or(TaskFormError::ProfileTaskMismatch)?;
    if refreshed_profile != original_profile
        || refreshed_profile.disabled
        || !refreshed_profile
            .tasks
            .iter()
            .any(|task| task.as_str() == declared_task.as_str())
    {
        return Err(TaskFormError::ProfileTaskMismatch);
    }

    request
        .validate(&refreshed)
        .map_err(|_| TaskFormError::InvalidNativeFields)?;

    Ok((request, Duration::from_millis(timeout_ms)))
}

fn preflight_direct_speech_fields(
    text: &str,
    instruction: &Option<String>,
    voice_reference: &Option<String>,
    reference_text: &Option<String>,
) -> Result<(), TaskFormError> {
    let mut total = 0usize;
    for size in [
        bounded_json_len(&text)?,
        bounded_json_len(instruction)?,
        bounded_json_len(voice_reference)?,
        bounded_json_len(reference_text)?,
    ] {
        if size > MAX_TASK_FORM_FIELD_BYTES {
            return Err(TaskFormError::FrameTooLarge);
        }
        total = total.saturating_add(size);
    }
    if total > MAX_TASK_FORM_TOTAL_BYTES {
        return Err(TaskFormError::FrameTooLarge);
    }
    Ok(())
}

fn preflight_direct_decision_fields(
    state: &Value,
    questions: &Map<String, Value>,
    images: &[String],
) -> Result<(), TaskFormError> {
    let state_bytes = bounded_json_len(state)?;
    let question_bytes = bounded_json_len(questions)?;
    let image_bytes = bounded_json_len(&images)?;
    validate_decision_images(images).map_err(|_| TaskFormError::InvalidNativeFields)?;
    if state_bytes > MAX_TASK_FORM_FIELD_BYTES
        || question_bytes > MAX_TASK_FORM_FIELD_BYTES
        || image_bytes > MAX_TASK_FORM_FIELD_BYTES
        || state_bytes
            .saturating_add(question_bytes)
            .saturating_add(image_bytes)
            > MAX_TASK_FORM_TOTAL_BYTES
    {
        return Err(TaskFormError::FrameTooLarge);
    }
    Ok(())
}

fn preflight_direct_embedding_fields(input: &[String]) -> Result<(), TaskFormError> {
    let mut total = 0usize;
    for text in input {
        let size = bounded_json_len(text)?;
        if size > MAX_TASK_FORM_FIELD_BYTES {
            return Err(TaskFormError::FrameTooLarge);
        }
        total = total.saturating_add(size);
        if total > MAX_TASK_FORM_TOTAL_BYTES {
            return Err(TaskFormError::FrameTooLarge);
        }
    }
    Ok(())
}

fn preflight_direct_workflow_fields(graph: &Value) -> Result<(), TaskFormError> {
    let size = bounded_json_len(graph)?;
    if size > MAX_TASK_FORM_FIELD_BYTES || size > MAX_TASK_FORM_TOTAL_BYTES {
        return Err(TaskFormError::FrameTooLarge);
    }
    Ok(())
}

fn bounded_json_len<T: Serialize>(value: &T) -> Result<usize, TaskFormError> {
    let mut counter = BoundedCounter {
        bytes: 0,
        exceeded: false,
    };
    if serde_json::to_writer(&mut counter, value).is_err() {
        return Err(if counter.exceeded {
            TaskFormError::FrameTooLarge
        } else {
            TaskFormError::InvalidRequest
        });
    }
    Ok(counter.bytes)
}

struct BoundedCounter {
    bytes: usize,
    exceeded: bool,
}

impl Write for BoundedCounter {
    fn write(&mut self, bytes: &[u8]) -> io::Result<usize> {
        let Some(total) = self.bytes.checked_add(bytes.len()) else {
            self.exceeded = true;
            return Err(io::Error::other("bounded JSON size counter"));
        };
        if total > MAX_TASK_FORM_TOTAL_BYTES {
            self.exceeded = true;
            return Err(io::Error::other("bounded JSON size counter"));
        }
        self.bytes = total;
        Ok(bytes.len())
    }

    fn flush(&mut self) -> io::Result<()> {
        Ok(())
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum TaskFormField {
    Timeout,
    DeclaredTask,
    MediaOperation,
    EmbeddingInputs,
    MediaWorkflowGraph,
    MediaScriptArgv,
    SpeechText,
    SpeechMode,
    SpeechInstruction,
    SpeechVoiceReference,
    SpeechReferenceText,
    DecisionState,
    DecisionQuestions,
    DecisionImages,
    Run,
}

impl TaskFormField {
    pub(crate) fn label(self) -> &'static str {
        match self {
            Self::Timeout => "Timeout (ms)",
            Self::DeclaredTask => "Declared task",
            Self::MediaOperation => "Media input kind",
            Self::EmbeddingInputs => "Embedding texts JSON array",
            Self::MediaWorkflowGraph => "Workflow graph JSON",
            Self::MediaScriptArgv => "Script argv JSON array",
            Self::SpeechText => "Speech text",
            Self::SpeechMode => "Speech mode",
            Self::SpeechInstruction => "Design instruction",
            Self::SpeechVoiceReference => "Voice reference path",
            Self::SpeechReferenceText => "Reference transcript",
            Self::DecisionState => "Decision state JSON",
            Self::DecisionQuestions => "Decision questions JSON",
            Self::DecisionImages => "Decision images data URL JSON array",
            Self::Run => "Run once",
        }
    }

    pub(crate) fn is_selector(self) -> bool {
        matches!(
            self,
            Self::DeclaredTask | Self::MediaOperation | Self::SpeechMode
        )
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum TaskFormMediaOperation {
    Workflow,
    Script,
    Speech,
}

impl TaskFormMediaOperation {
    pub(crate) const ALL: [Self; 3] = [Self::Workflow, Self::Script, Self::Speech];

    pub(crate) fn label(self) -> &'static str {
        match self {
            Self::Workflow => "workflow graph",
            Self::Script => "native script argv",
            Self::Speech => "typed speech",
        }
    }
}

impl SpeechMode {
    pub(crate) const BREEZE_TTS_FORM_MODES: [Self; 2] = [Self::Standard, Self::Streaming];
    pub(crate) const TASK_FORM_MODES: [Self; 4] = [
        Self::Standard,
        Self::VoiceDesign,
        Self::VoiceClone,
        Self::Streaming,
    ];

    pub(crate) fn task_form_label(self) -> &'static str {
        match self {
            Self::Standard => "standard (tts)",
            Self::VoiceDesign => "design",
            Self::VoiceClone => "clone (clon)",
            Self::Streaming => "streaming (tts)",
        }
    }
}

#[derive(Default)]
pub(crate) struct TaskFormValues {
    pub(crate) timeout: String,
    pub(crate) embedding_inputs: String,
    pub(crate) workflow_graph: String,
    pub(crate) script_argv: String,
    pub(crate) speech_text: String,
    pub(crate) speech_instruction: String,
    pub(crate) speech_voice_reference: String,
    pub(crate) speech_reference_text: String,
    pub(crate) decision_state: String,
    pub(crate) decision_questions: String,
    pub(crate) decision_images: String,
}

impl TaskFormValues {
    pub(crate) fn total_bytes(&self) -> usize {
        [
            self.timeout.len(),
            self.embedding_inputs.len(),
            self.workflow_graph.len(),
            self.script_argv.len(),
            self.speech_text.len(),
            self.speech_instruction.len(),
            self.speech_voice_reference.len(),
            self.speech_reference_text.len(),
            self.decision_state.len(),
            self.decision_questions.len(),
            self.decision_images.len(),
        ]
        .into_iter()
        .fold(0usize, usize::saturating_add)
    }

    fn clear_media_inputs(&mut self) {
        self.workflow_graph.clear();
        self.script_argv.clear();
        self.speech_text.clear();
        self.speech_instruction.clear();
        self.speech_voice_reference.clear();
        self.speech_reference_text.clear();
    }
}

/// Sensitive form contents are kept only in this transient editor and never
/// formatted through Debug, status text, or activity logs.
pub(crate) struct TaskFormEditor {
    pub(crate) profile: crate::control::catalog::ProfileKey,
    pub(crate) profile_snapshot: CatalogProfile,
    pub(crate) direct_native_decision: bool,
    pub(crate) direct_native_decision_images: bool,
    pub(crate) direct_breeze_speech: bool,
    pub(crate) direct_native_music: bool,
    pub(crate) direct_native_h3: bool,
    pub(crate) direct_blender_headless: bool,
    pub(crate) direct_comfy_workflow: bool,
    pub(crate) direct_language_embeddings: bool,
    pub(crate) declared_tasks: Vec<String>,
    pub(crate) selected_task: Option<usize>,
    pub(crate) media_operation: Option<TaskFormMediaOperation>,
    pub(crate) speech_mode: Option<SpeechMode>,
    pub(crate) fields: Vec<TaskFormField>,
    pub(crate) active: usize,
    pub(crate) cursor_byte: usize,
    pub(crate) values: TaskFormValues,
}

impl TaskFormEditor {
    pub(crate) fn new_with_direct_embeddings(
        profile: &CatalogProfile,
        direct_language_embeddings: bool,
    ) -> Self {
        let direct_native_decision = is_direct_native_decision_profile(profile);
        let direct_native_decision_images = direct_native_decision
            && crate::control::requests::decision_profile_supports_images(profile);
        let direct_breeze_speech = is_direct_breeze_speech_profile(profile);
        let direct_native_music = is_direct_cuda_music_profile(profile);
        let direct_native_h3 = is_direct_cuda_h3_profile(profile);
        let direct_blender_headless = is_direct_blender_headless_profile(profile);
        #[cfg(target_os = "linux")]
        let direct_comfy_workflow = is_direct_comfy_workflow_profile(profile);
        #[cfg(not(target_os = "linux"))]
        let direct_comfy_workflow = false;
        let direct_language_embeddings = direct_language_embeddings
            && profile.key.lane == Lane::Language
            && profile
                .tasks
                .iter()
                .any(|task| task.as_str() == "embeddings");
        let mut declared_tasks = profile
            .tasks
            .iter()
            .map(|task| task.as_str().to_owned())
            .collect::<Vec<_>>();
        if direct_breeze_speech {
            declared_tasks.retain(|task| matches!(task.as_str(), "tts" | "clon" | "design"));
        }
        if direct_native_music {
            declared_tasks.retain(|task| task == "music");
        }
        if direct_native_h3 {
            declared_tasks.retain(|task| matches!(task.as_str(), "music" | "tts"));
        }
        if direct_blender_headless {
            declared_tasks.retain(|task| matches!(task.as_str(), "3d" | "render" | "image"));
        }
        if profile.key.lane == Lane::Language
            && profile
                .tasks
                .iter()
                .any(|task| task.as_str() == "embeddings")
        {
            declared_tasks.retain(|task| task == "embeddings");
        }
        let mut editor = Self {
            profile: profile.key.clone(),
            profile_snapshot: profile.clone(),
            direct_native_decision,
            direct_native_decision_images,
            direct_breeze_speech,
            direct_native_music,
            direct_native_h3,
            direct_blender_headless,
            direct_comfy_workflow,
            direct_language_embeddings,
            declared_tasks,
            selected_task: None,
            media_operation: None,
            speech_mode: None,
            fields: Vec::new(),
            active: 0,
            cursor_byte: 0,
            values: TaskFormValues::default(),
        };
        if direct_native_decision
            || direct_breeze_speech
            || editor.is_direct_script_media()
            || direct_comfy_workflow
            || direct_language_embeddings
        {
            // Foreground native work has no caller ID to retain. A useful
            // bounded timeout keeps the direct path keyboard-first.
            editor.values.timeout = "30000".into();
        }
        if direct_native_decision {
            editor.values.decision_state = "{}".into();
            editor.selected_task = editor
                .declared_tasks
                .iter()
                .position(|task| task == "decision");
        }
        if direct_native_decision_images {
            editor.values.decision_images = "[]".into();
        }
        if direct_breeze_speech {
            editor.selected_task = editor
                .declared_tasks
                .iter()
                .position(|task| task == "tts")
                .or_else(|| (!editor.declared_tasks.is_empty()).then_some(0));
            editor.media_operation = Some(TaskFormMediaOperation::Speech);
            editor.speech_mode = Some(SpeechMode::Standard);
        }
        if direct_native_music {
            editor.selected_task = editor
                .declared_tasks
                .iter()
                .position(|task| task == "music");
            editor.media_operation = Some(TaskFormMediaOperation::Script);
        }
        if direct_native_h3 {
            editor.selected_task = editor
                .declared_tasks
                .iter()
                .position(|task| task == "music")
                .or_else(|| (!editor.declared_tasks.is_empty()).then_some(0));
            editor.media_operation = Some(TaskFormMediaOperation::Script);
        }
        if direct_blender_headless {
            editor.selected_task = editor
                .declared_tasks
                .iter()
                .position(|task| task == "3d")
                .or_else(|| (!editor.declared_tasks.is_empty()).then_some(0));
            editor.media_operation = Some(TaskFormMediaOperation::Script);
        }
        if direct_comfy_workflow {
            editor.media_operation = Some(TaskFormMediaOperation::Workflow);
        }
        if direct_language_embeddings {
            editor.selected_task = editor
                .declared_tasks
                .iter()
                .position(|task| task == "embeddings");
        }
        editor.refresh_fields();
        editor
    }

    pub(crate) fn is_direct_native(&self) -> bool {
        self.direct_native_decision
            || self.direct_breeze_speech
            || self.is_direct_script_media()
            || self.direct_comfy_workflow
            || self.direct_language_embeddings
    }

    pub(crate) fn is_direct_script_media(&self) -> bool {
        self.direct_native_music || self.direct_native_h3 || self.direct_blender_headless
    }

    pub(crate) fn refresh_fields(&mut self) {
        let mut fields = Vec::with_capacity(8);
        fields.push(TaskFormField::Timeout);
        if !self.direct_native_decision
            && (!self.direct_breeze_speech || self.declared_tasks.len() > 1)
            && (!self.is_direct_script_media() || self.declared_tasks.len() > 1)
            && !self.direct_language_embeddings
        {
            fields.push(TaskFormField::DeclaredTask);
        }
        match self.profile.lane {
            Lane::Language => {
                if self
                    .selected_task
                    .and_then(|index| self.declared_tasks.get(index))
                    .is_some_and(|task| task == "embeddings")
                {
                    fields.push(TaskFormField::EmbeddingInputs);
                }
            }
            Lane::Decisions => {
                fields.extend([
                    TaskFormField::DecisionState,
                    TaskFormField::DecisionQuestions,
                ]);
                if self.direct_native_decision_images {
                    fields.push(TaskFormField::DecisionImages);
                }
            }
            Lane::Media => {
                if self.direct_breeze_speech {
                    match self
                        .selected_task
                        .and_then(|index| self.declared_tasks.get(index))
                        .map(String::as_str)
                    {
                        Some("tts") => {
                            fields.extend([TaskFormField::SpeechText, TaskFormField::SpeechMode])
                        }
                        Some("design") => fields
                            .extend([TaskFormField::SpeechText, TaskFormField::SpeechInstruction]),
                        Some("clon") => fields.extend([
                            TaskFormField::SpeechText,
                            TaskFormField::SpeechVoiceReference,
                            TaskFormField::SpeechReferenceText,
                        ]),
                        _ => fields.push(TaskFormField::SpeechText),
                    }
                } else if self.direct_comfy_workflow {
                    fields.push(TaskFormField::MediaWorkflowGraph);
                } else if self.is_direct_script_media() {
                    fields.push(TaskFormField::MediaScriptArgv);
                } else {
                    fields.push(TaskFormField::MediaOperation);
                    match self.media_operation {
                        Some(TaskFormMediaOperation::Workflow) => {
                            fields.push(TaskFormField::MediaWorkflowGraph);
                        }
                        Some(TaskFormMediaOperation::Script) => {
                            fields.push(TaskFormField::MediaScriptArgv);
                        }
                        Some(TaskFormMediaOperation::Speech) => fields.extend([
                            TaskFormField::SpeechText,
                            TaskFormField::SpeechMode,
                            TaskFormField::SpeechInstruction,
                            TaskFormField::SpeechVoiceReference,
                            TaskFormField::SpeechReferenceText,
                        ]),
                        None => {}
                    }
                }
            }
        }
        fields.push(TaskFormField::Run);
        self.fields = fields;
        self.active = self.active.min(self.fields.len().saturating_sub(1));
        self.sync_cursor();
    }

    pub(crate) fn active_field(&self) -> TaskFormField {
        self.fields[self.active]
    }

    pub(crate) fn current_text(&self) -> Option<&str> {
        self.value(self.active_field()).map(String::as_str)
    }

    pub(crate) fn current_text_mut(&mut self) -> Option<&mut String> {
        self.value_mut(self.active_field())
    }

    pub(crate) fn value(&self, field: TaskFormField) -> Option<&String> {
        match field {
            TaskFormField::Timeout => Some(&self.values.timeout),
            TaskFormField::EmbeddingInputs => Some(&self.values.embedding_inputs),
            TaskFormField::MediaWorkflowGraph => Some(&self.values.workflow_graph),
            TaskFormField::MediaScriptArgv => Some(&self.values.script_argv),
            TaskFormField::SpeechText => Some(&self.values.speech_text),
            TaskFormField::SpeechInstruction => Some(&self.values.speech_instruction),
            TaskFormField::SpeechVoiceReference => Some(&self.values.speech_voice_reference),
            TaskFormField::SpeechReferenceText => Some(&self.values.speech_reference_text),
            TaskFormField::DecisionState => Some(&self.values.decision_state),
            TaskFormField::DecisionQuestions => Some(&self.values.decision_questions),
            TaskFormField::DecisionImages => Some(&self.values.decision_images),
            TaskFormField::DeclaredTask
            | TaskFormField::MediaOperation
            | TaskFormField::SpeechMode
            | TaskFormField::Run => None,
        }
    }

    pub(crate) fn value_mut(&mut self, field: TaskFormField) -> Option<&mut String> {
        match field {
            TaskFormField::Timeout => Some(&mut self.values.timeout),
            TaskFormField::EmbeddingInputs => Some(&mut self.values.embedding_inputs),
            TaskFormField::MediaWorkflowGraph => Some(&mut self.values.workflow_graph),
            TaskFormField::MediaScriptArgv => Some(&mut self.values.script_argv),
            TaskFormField::SpeechText => Some(&mut self.values.speech_text),
            TaskFormField::SpeechInstruction => Some(&mut self.values.speech_instruction),
            TaskFormField::SpeechVoiceReference => Some(&mut self.values.speech_voice_reference),
            TaskFormField::SpeechReferenceText => Some(&mut self.values.speech_reference_text),
            TaskFormField::DecisionState => Some(&mut self.values.decision_state),
            TaskFormField::DecisionQuestions => Some(&mut self.values.decision_questions),
            TaskFormField::DecisionImages => Some(&mut self.values.decision_images),
            TaskFormField::DeclaredTask
            | TaskFormField::MediaOperation
            | TaskFormField::SpeechMode
            | TaskFormField::Run => None,
        }
    }

    pub(crate) fn field_display(&self, field: TaskFormField) -> String {
        match field {
            TaskFormField::DeclaredTask => self
                .selected_task
                .and_then(|index| self.declared_tasks.get(index))
                .cloned()
                .unwrap_or_else(|| "(choose with ↑/↓)".into()),
            TaskFormField::MediaOperation => self
                .media_operation
                .map(TaskFormMediaOperation::label)
                .unwrap_or("(choose with ↑/↓)")
                .to_owned(),
            TaskFormField::SpeechMode => self
                .speech_mode
                .map(SpeechMode::task_form_label)
                .unwrap_or("(choose with ↑/↓)")
                .to_owned(),
            TaskFormField::Run => "Ctrl+Enter or focus this row and press Enter".into(),
            text_field => self
                .value(text_field)
                .filter(|value| !value.is_empty())
                .map(|value| safe_form_preview(value, 88))
                .unwrap_or_else(|| "(empty)".into()),
        }
    }

    pub(crate) fn move_focus(&mut self, direction: isize) {
        let count = self.fields.len();
        if count == 0 {
            return;
        }
        self.active = if direction < 0 {
            (self.active + count - 1) % count
        } else {
            (self.active + 1) % count
        };
        self.sync_cursor();
    }

    pub(crate) fn sync_cursor(&mut self) {
        self.cursor_byte = self
            .value(self.active_field())
            .map_or(0, |value| value.len());
    }

    pub(crate) fn cycle_selector(&mut self, direction: isize) -> bool {
        match self.active_field() {
            TaskFormField::DeclaredTask => {
                let Some(index) =
                    next_selection(self.selected_task, self.declared_tasks.len(), direction)
                else {
                    return false;
                };
                self.selected_task = Some(index);
                self.refresh_fields();
                true
            }
            TaskFormField::MediaOperation => {
                let Some(index) = next_selection(
                    self.media_operation.map(|operation| {
                        TaskFormMediaOperation::ALL
                            .iter()
                            .position(|candidate| *candidate == operation)
                            .unwrap_or(0)
                    }),
                    TaskFormMediaOperation::ALL.len(),
                    direction,
                ) else {
                    return false;
                };
                let operation = TaskFormMediaOperation::ALL[index];
                if self.media_operation != Some(operation) {
                    self.values.clear_media_inputs();
                    self.speech_mode = None;
                    self.media_operation = Some(operation);
                    self.refresh_fields();
                }
                true
            }
            TaskFormField::SpeechMode => {
                let modes: &[SpeechMode] = if self.direct_breeze_speech {
                    &SpeechMode::BREEZE_TTS_FORM_MODES
                } else {
                    &SpeechMode::TASK_FORM_MODES
                };
                let Some(index) = next_selection(
                    self.speech_mode
                        .and_then(|mode| modes.iter().position(|candidate| *candidate == mode)),
                    modes.len(),
                    direction,
                ) else {
                    return false;
                };
                self.speech_mode = Some(modes[index]);
                true
            }
            _ => false,
        }
    }

    pub(crate) fn insert_char(&mut self, character: char) -> bool {
        if character.is_control() {
            return false;
        }
        self.insert_text(&character.to_string())
    }

    pub(crate) fn insert_newline(&mut self) -> bool {
        self.insert_text("\n")
    }

    pub(crate) fn insert_text(&mut self, input: &str) -> bool {
        let Some(field) = self.current_text() else {
            return false;
        };
        let field_limit = match self.active_field() {
            TaskFormField::Timeout => 32,
            _ => MAX_TASK_FORM_FIELD_BYTES,
        };
        if field.len().saturating_add(input.len()) > field_limit
            || self.values.total_bytes().saturating_add(input.len()) > MAX_TASK_FORM_TOTAL_BYTES
        {
            return false;
        }
        let cursor = self.cursor_byte.min(field.len());
        {
            let Some(field) = self.current_text_mut() else {
                return false;
            };
            field.insert_str(cursor, input);
        }
        self.cursor_byte = cursor + input.len();
        true
    }

    pub(crate) fn backspace(&mut self) {
        let cursor_byte = self.cursor_byte;
        let previous = {
            let Some(field) = self.current_text_mut() else {
                return;
            };
            let Some((previous, _)) = field[..cursor_byte].char_indices().next_back() else {
                return;
            };
            field.remove(previous);
            previous
        };
        self.cursor_byte = previous;
    }

    pub(crate) fn move_cursor(&mut self, direction: isize) {
        let Some(field) = self.current_text() else {
            return;
        };
        let cursor_byte = if direction < 0 {
            field[..self.cursor_byte]
                .char_indices()
                .next_back()
                .map_or(0, |(index, _)| index)
        } else {
            self.cursor_byte
                + field[self.cursor_byte..]
                    .chars()
                    .next()
                    .map_or(0, char::len_utf8)
        };
        self.cursor_byte = cursor_byte;
    }

    pub(crate) fn move_cursor_edge(&mut self, to_end: bool) {
        if let Some(cursor_byte) = self
            .current_text()
            .map(|field| if to_end { field.len() } else { 0 })
        {
            self.cursor_byte = cursor_byte;
        }
    }

    pub(crate) fn to_draft(&self) -> Result<TaskFormDraft, TaskFormError> {
        let timeout_ms = self
            .values
            .timeout
            .parse::<u64>()
            .map_err(|_| TaskFormError::InvalidRequest)?;
        let selected_task = self
            .selected_task
            .and_then(|index| self.declared_tasks.get(index))
            .ok_or(TaskFormError::ProfileTaskMismatch)?;
        let declared_task = crate::control::catalog::Task::new(selected_task.clone())
            .map_err(|_| TaskFormError::ProfileTaskMismatch)?;
        let fields = match self.profile.lane {
            Lane::Language if selected_task == "embeddings" => TaskFields::LanguageEmbeddings {
                input: serde_json::from_str(&self.values.embedding_inputs)
                    .map_err(|_| TaskFormError::InvalidNativeFields)?,
            },
            Lane::Language => return Err(TaskFormError::ProfileTaskMismatch),
            Lane::Decisions => TaskFields::Decisions {
                state: serde_json::from_str(&self.values.decision_state)
                    .map_err(|_| TaskFormError::InvalidNativeFields)?,
                questions: serde_json::from_str(&self.values.decision_questions)
                    .map_err(|_| TaskFormError::InvalidNativeFields)?,
                images: if self.direct_native_decision_images {
                    serde_json::from_str(&self.values.decision_images)
                        .map_err(|_| TaskFormError::InvalidNativeFields)?
                } else {
                    Vec::new()
                },
            },
            Lane::Media => match self
                .media_operation
                .ok_or(TaskFormError::InvalidNativeFields)?
            {
                TaskFormMediaOperation::Workflow => TaskFields::MediaWorkflow {
                    graph: serde_json::from_str(&self.values.workflow_graph)
                        .map_err(|_| TaskFormError::InvalidNativeFields)?,
                },
                TaskFormMediaOperation::Script => TaskFields::MediaScript {
                    args: serde_json::from_str(&self.values.script_argv)
                        .map_err(|_| TaskFormError::InvalidNativeFields)?,
                },
                TaskFormMediaOperation::Speech => TaskFields::Speech {
                    text: self.values.speech_text.clone(),
                    mode: if self.direct_breeze_speech {
                        match selected_task.as_str() {
                            "tts" => match self.speech_mode {
                                Some(mode @ (SpeechMode::Standard | SpeechMode::Streaming)) => mode,
                                _ => return Err(TaskFormError::InvalidNativeFields),
                            },
                            "design" => SpeechMode::VoiceDesign,
                            "clon" => SpeechMode::VoiceClone,
                            _ => return Err(TaskFormError::InvalidNativeFields),
                        }
                    } else {
                        self.speech_mode.ok_or(TaskFormError::InvalidNativeFields)?
                    },
                    instruction: if !self.direct_breeze_speech || selected_task == "design" {
                        nonempty_form_field(&self.values.speech_instruction)
                    } else {
                        None
                    },
                    voice_reference: if !self.direct_breeze_speech || selected_task == "clon" {
                        nonempty_form_field(&self.values.speech_voice_reference)
                    } else {
                        None
                    },
                    reference_text: if !self.direct_breeze_speech || selected_task == "clon" {
                        nonempty_form_field(&self.values.speech_reference_text)
                    } else {
                        None
                    },
                },
            },
        };
        Ok(TaskFormDraft::new(
            self.profile.clone(),
            declared_task,
            timeout_ms,
            fields,
        ))
    }
}

fn next_selection(current: Option<usize>, count: usize, direction: isize) -> Option<usize> {
    if count == 0 {
        return None;
    }
    Some(match current {
        Some(index) if direction < 0 => (index + count - 1) % count,
        Some(index) => (index + 1) % count,
        None if direction < 0 => count - 1,
        None => 0,
    })
}

fn nonempty_form_field(value: &str) -> Option<String> {
    (!value.is_empty()).then(|| value.to_owned())
}

fn safe_form_preview(value: &str, max_chars: usize) -> String {
    let mut rendered = String::new();
    let mut characters = value.chars();
    for character in characters.by_ref().take(max_chars) {
        if character == '\n' {
            rendered.push('↵');
        } else if character.is_control() {
            rendered.push(' ');
        } else {
            rendered.push(character);
        }
    }
    if characters.next().is_some() {
        rendered.push('…');
    }
    rendered
}

/// A bounded, control-safe single-line window around the byte cursor.
/// Native JSON/newlines stay unchanged in memory; only their display is escaped.
pub(crate) fn task_form_text_window(value: &str, cursor: usize, columns: usize) -> (String, usize) {
    let Some(before) = value.get(..cursor) else {
        return (String::new(), 0);
    };
    if columns == 0 {
        return (String::new(), 0);
    }
    let display_char = |character: char| {
        if character == '\n' {
            '↵'
        } else if character.is_control() {
            ' '
        } else {
            character
        }
    };
    let mut start = cursor;
    let mut before_width = 0usize;
    for (index, character) in before.char_indices().rev().take(512) {
        let width = unicode_width::UnicodeWidthChar::width(display_char(character)).unwrap_or(0);
        if before_width.saturating_add(width) > columns.saturating_sub(2) {
            break;
        }
        start = index;
        before_width += width;
    }
    let mut visible = String::new();
    let mut width = 0usize;
    if start > 0 {
        visible.push('…');
        width = 1;
    }
    let cursor_column = (width + before_width).min(columns.saturating_sub(1));
    for character in value[start..].chars().take(512) {
        let character = display_char(character);
        let character_width = unicode_width::UnicodeWidthChar::width(character).unwrap_or(0);
        if width.saturating_add(character_width) > columns {
            break;
        }
        visible.push(character);
        width += character_width;
    }
    (visible, cursor_column)
}

#[cfg(test)]
mod tests {
    use super::*;

    use std::fs;

    use serde_json::json;
    use tempfile::TempDir;

    use super::super::requests::SpeechInput;

    fn catalog() -> Catalog {
        Catalog::load(env!("CARGO_MANIFEST_DIR")).unwrap()
    }

    fn cpu_breeze_catalog() -> (TempDir, Catalog) {
        let temporary = tempfile::tempdir().unwrap();
        let root = temporary.path();
        fs::create_dir_all(root).unwrap();
        fs::create_dir_all(root).unwrap();
        fs::write(
            root.join("llama-swap.yaml"),
            "models:\n  fixture-chat:\n    cmd: server\n",
        )
        .unwrap();
        fs::write(
            root.join("media-runtimes.json"),
            serde_json::json!({
                "schema_version": 1,
                "profiles": [{
                    "id": CPU_BREEZE_PROFILE_ID,
                    "name": "CPU Breeze fixture",
                    "runtime": "audio.cpp",
                    "device": "cpu",
                    "tasks": ["tts", "clon", "design"],
                    "script": "media-models/generate-breeze-tts-2.sh"
                }, {
                    "id": "breeze-tts-2",
                    "name": "CUDA Breeze fixture",
                    "runtime": "audio.cpp",
                    "device": "cuda",
                    "tasks": ["tts", "clon", "design"],
                    "script": "media-models/generate-breeze-tts-2.sh"
                }]
            })
            .to_string(),
        )
        .unwrap();
        fs::write(
            root.join("decision-runtimes.json"),
            r#"{"version":"1.0","profiles":[]}"#,
        )
        .unwrap();
        let catalog = Catalog::load(root).unwrap();
        (temporary, catalog)
    }

    fn embedding_catalog() -> (TempDir, Catalog) {
        let temporary = tempfile::tempdir().unwrap();
        let root = temporary.path();
        fs::create_dir_all(root).unwrap();
        fs::create_dir_all(root).unwrap();
        fs::write(
            root.join("llama-swap.yaml"),
            "models:\n  fixture-embeddings:\n    cmd: |\n      llama-server --embedding\n",
        )
        .unwrap();
        fs::write(
            root.join("media-runtimes.json"),
            r#"{"schema_version":1,"profiles":[]}"#,
        )
        .unwrap();
        fs::write(
            root.join("decision-runtimes.json"),
            r#"{"version":"1.0","profiles":[]}"#,
        )
        .unwrap();
        let catalog = Catalog::load(root).unwrap();
        (temporary, catalog)
    }

    fn comfy_workflow_catalog() -> (TempDir, Catalog) {
        let temporary = tempfile::tempdir().unwrap();
        let root = temporary.path();
        fs::create_dir_all(root).unwrap();
        fs::create_dir_all(root).unwrap();
        fs::write(
            root.join("llama-swap.yaml"),
            "models:\n  fixture-chat:\n    cmd: server\n",
        )
        .unwrap();
        fs::write(
            root.join("media-runtimes.json"),
            serde_json::json!({
                "schema_version": 1,
                "profiles": [{
                    "id": "fixture-workflow",
                    "name": "Comfy workflow fixture",
                    "runtime": "ComfyUI",
                    "tasks": ["image", "video", "music"],
                    "script": "media-models/comfy.sh"
                }]
            })
            .to_string(),
        )
        .unwrap();
        fs::write(
            root.join("decision-runtimes.json"),
            r#"{"version":"1.0","profiles":[]}"#,
        )
        .unwrap();
        let catalog = Catalog::load(root).unwrap();
        (temporary, catalog)
    }

    fn profile(lane: super::super::catalog::Lane, id: &str) -> ProfileKey {
        ProfileKey::new(lane, id).unwrap()
    }

    fn task(name: &str) -> Task {
        Task::new(name).unwrap()
    }

    fn direct_error(
        result: Result<
            (
                super::super::requests::InferenceRequest,
                std::time::Duration,
            ),
            TaskFormError,
        >,
    ) -> TaskFormError {
        match result {
            Err(error) => error,
            Ok(_) => panic!("expected a fixed direct task-form error"),
        }
    }

    fn language_embedding_fields() -> TaskFields {
        TaskFields::LanguageEmbeddings {
            input: vec![
                "private system instruction".into(),
                "private user input".into(),
                "earlier assistant output".into(),
            ],
        }
    }

    fn speech_fields(mode: SpeechMode) -> TaskFields {
        let input = match mode {
            SpeechMode::Standard => SpeechInput {
                text: "hello there".into(),
                mode,
                instruction: None,
                voice_reference: None,
                reference_text: None,
            },
            SpeechMode::VoiceDesign => SpeechInput {
                text: "hello there".into(),
                mode,
                instruction: Some("warm alto voice".into()),
                voice_reference: None,
                reference_text: None,
            },
            SpeechMode::VoiceClone => SpeechInput {
                text: "hello there".into(),
                mode,
                instruction: None,
                voice_reference: Some("/private/reference.wav".into()),
                reference_text: Some("spoken words".into()),
            },
            SpeechMode::Streaming => SpeechInput {
                text: "hello there".into(),
                mode,
                instruction: None,
                voice_reference: None,
                reference_text: None,
            },
        };
        TaskFields::Speech {
            text: input.text,
            mode: input.mode,
            instruction: input.instruction,
            voice_reference: input
                .voice_reference
                .map(|path| path.to_string_lossy().into_owned()),
            reference_text: input.reference_text,
        }
    }

    #[test]
    fn direct_native_builder_returns_typed_decision() {
        let mut questions = Map::new();
        questions.insert(
            "route".into(),
            json!({"type": "choice", "criteria": {"yes": "Proceed", "no": "Stop"}}),
        );
        let draft = TaskFormDraft::new(
            profile(super::super::catalog::Lane::Decisions, "vllm-d3-flash"),
            task("decision"),
            120_000,
            TaskFields::Decisions {
                state: json!({"ready": true}),
                questions,
                images: Vec::new(),
            },
        );

        let (request, timeout) = build_direct_native(&catalog(), draft).unwrap();
        assert_eq!(timeout, std::time::Duration::from_secs(120));
        let super::super::requests::InferenceRequest::Decision {
            profile: selected,
            state,
            questions,
            images,
        } = request
        else {
            panic!("direct decision fields build an inference request")
        };
        assert_eq!(
            selected,
            profile(super::super::catalog::Lane::Decisions, "vllm-d3-flash")
        );
        assert_eq!(state, json!({"ready": true}));
        assert_eq!(questions["route"]["type"], "choice");
        assert!(images.is_empty());
    }

    #[test]
    fn direct_native_builder_accepts_bounded_language_embeddings() {
        let (_temporary, catalog) = embedding_catalog();
        let (request, timeout) = build_direct_native(
            &catalog,
            TaskFormDraft::new(
                profile(super::super::catalog::Lane::Language, "fixture-embeddings"),
                task("embeddings"),
                45_000,
                language_embedding_fields(),
            ),
        )
        .unwrap();
        assert_eq!(timeout, std::time::Duration::from_secs(45));
        let super::super::requests::InferenceRequest::Embeddings {
            profile: selected,
            input,
        } = request
        else {
            panic!("direct embedding fields build a typed embeddings request")
        };
        assert_eq!(
            selected,
            profile(super::super::catalog::Lane::Language, "fixture-embeddings")
        );
        assert_eq!(input.len(), 3);
        assert_eq!(input[0], "private system instruction");

        for (profile_lane, task_name, input) in [
            (
                super::super::catalog::Lane::Decisions,
                "embeddings",
                vec!["alpha".into()],
            ),
            (
                super::super::catalog::Lane::Language,
                "chat",
                vec!["alpha".into()],
            ),
            (
                super::super::catalog::Lane::Language,
                "embeddings",
                Vec::new(),
            ),
            (
                super::super::catalog::Lane::Language,
                "embeddings",
                vec!["\0".into()],
            ),
        ] {
            let error = direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(profile_lane, "fixture-embeddings"),
                    task(task_name),
                    30_000,
                    TaskFields::LanguageEmbeddings { input },
                ),
            ));
            assert_eq!(
                error,
                if profile_lane != super::super::catalog::Lane::Language
                    || task_name != "embeddings"
                {
                    TaskFormError::ProfileTaskMismatch
                } else {
                    TaskFormError::InvalidNativeFields
                }
            );
        }

        let too_large = vec!["x".repeat(MAX_TASK_FORM_FIELD_BYTES + 1)];
        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Language, "fixture-embeddings"),
                    task("embeddings"),
                    30_000,
                    TaskFields::LanguageEmbeddings { input: too_large },
                ),
            )),
            TaskFormError::FrameTooLarge
        );

        let too_much_total = vec!["x".repeat(470_000), "y".repeat(470_000)];
        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Language, "fixture-embeddings"),
                    task("embeddings"),
                    30_000,
                    TaskFields::LanguageEmbeddings {
                        input: too_much_total,
                    },
                ),
            )),
            TaskFormError::FrameTooLarge
        );
    }

    #[test]
    fn direct_workflow_builder_accepts_image_video_and_music_tasks() {
        let (_temporary, catalog) = comfy_workflow_catalog();
        for declared_task in ["image", "video", "music"] {
            let (request, _) = build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Media, "fixture-workflow"),
                    task(declared_task),
                    60_000,
                    TaskFields::MediaWorkflow {
                        graph: json!({"1": {"class_type": "FixtureNode", "inputs": {}}}),
                    },
                ),
            )
            .unwrap();
            assert_eq!(request.task(), declared_task);
        }

        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Media, "fixture-workflow"),
                    task("audio"),
                    60_000,
                    TaskFields::MediaWorkflow {
                        graph: json!({"1": {"class_type": "FixtureNode", "inputs": {}}}),
                    },
                ),
            )),
            TaskFormError::ProfileTaskMismatch
        );
    }

    #[test]
    fn direct_native_builder_accepts_cpu_breeze_modes_and_rejects_field_conflicts() {
        let (_temporary, catalog) = cpu_breeze_catalog();
        for (mode, declared_task) in [
            (SpeechMode::Standard, "tts"),
            (SpeechMode::VoiceDesign, "design"),
            (SpeechMode::VoiceClone, "clon"),
            (SpeechMode::Streaming, "tts"),
        ] {
            let draft = TaskFormDraft::new(
                profile(super::super::catalog::Lane::Media, CPU_BREEZE_PROFILE_ID),
                task(declared_task),
                120_000,
                speech_fields(mode),
            );

            let (request, timeout) = build_direct_native(&catalog, draft).unwrap();
            assert_eq!(timeout, std::time::Duration::from_secs(120));
            let super::super::requests::InferenceRequest::Media {
                profile: selected,
                input: super::super::requests::MediaInput::Speech(input),
            } = request
            else {
                panic!("direct speech fields build a typed media request")
            };
            assert_eq!(selected.profile_id.as_str(), CPU_BREEZE_PROFILE_ID);
            assert_eq!(input.mode, mode);
            assert_eq!(input.text, "hello there");
            assert_eq!(
                input.instruction.as_deref(),
                (mode == SpeechMode::VoiceDesign).then_some("warm alto voice")
            );
            if mode == SpeechMode::VoiceClone {
                assert!(input.voice_reference.is_some());
                assert_eq!(input.reference_text.as_deref(), Some("spoken words"));
            }
        }

        for (mode, declared_task, instruction, voice_reference, reference_text) in [
            (SpeechMode::Standard, "tts", Some("extra"), None, None),
            (SpeechMode::VoiceDesign, "design", None, None, None),
            (SpeechMode::VoiceDesign, "design", Some("   "), None, None),
            (
                SpeechMode::VoiceClone,
                "clon",
                None,
                None,
                Some("spoken words"),
            ),
            (
                SpeechMode::VoiceClone,
                "clon",
                None,
                Some("/private/reference.wav"),
                None,
            ),
            (
                SpeechMode::VoiceClone,
                "clon",
                Some("not allowed"),
                Some("/private/reference.wav"),
                Some("spoken words"),
            ),
            (
                SpeechMode::Streaming,
                "tts",
                None,
                None,
                Some("unexpected reference"),
            ),
        ] {
            let result = build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Media, CPU_BREEZE_PROFILE_ID),
                    task(declared_task),
                    30_000,
                    TaskFields::Speech {
                        text: "hello there".into(),
                        mode,
                        instruction: instruction.map(str::to_owned),
                        voice_reference: voice_reference.map(str::to_owned),
                        reference_text: reference_text.map(str::to_owned),
                    },
                ),
            );
            assert_eq!(direct_error(result), TaskFormError::InvalidNativeFields);
        }

        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Media, CPU_BREEZE_PROFILE_ID),
                    task("tts"),
                    30_000,
                    speech_fields(SpeechMode::VoiceDesign),
                ),
            )),
            TaskFormError::ProfileTaskMismatch
        );

        for (mode, declared_task) in [
            (SpeechMode::Standard, "tts"),
            (SpeechMode::VoiceDesign, "design"),
            (SpeechMode::VoiceClone, "clon"),
            (SpeechMode::Streaming, "tts"),
        ] {
            // Building a declared CUDA request does not grant GPU admission.
            // The shared runner still requires an explicit idle operator window.
            let (request, _) = build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Media, "breeze-tts-2"),
                    task(declared_task),
                    30_000,
                    speech_fields(mode),
                ),
            )
            .unwrap();
            assert_eq!(request.task(), declared_task);
        }
    }

    #[test]
    fn direct_native_builder_rejects_wrong_profile_fields_and_timeout() {
        let catalog = catalog();
        let fields = || TaskFields::Decisions {
            state: json!({"ready": true}),
            questions: Map::from_iter([("route".into(), json!({"type": "rank"}))]),
            images: Vec::new(),
        };

        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Media, "breeze-tts-2"),
                    task("decision"),
                    30_000,
                    fields(),
                ),
            )),
            TaskFormError::ProfileTaskMismatch
        );
        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Decisions, "vllm-d3-flash"),
                    task("not-decision"),
                    30_000,
                    fields(),
                ),
            )),
            TaskFormError::ProfileTaskMismatch
        );
        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Decisions, "vllm-d3-flash"),
                    task("decision"),
                    30_000,
                    language_embedding_fields(),
                ),
            )),
            TaskFormError::ProfileTaskMismatch
        );
        for timeout_ms in [0, MAX_DIRECT_TIMEOUT_MS + 1] {
            assert_eq!(
                direct_error(build_direct_native(
                    &catalog,
                    TaskFormDraft::new(
                        profile(super::super::catalog::Lane::Decisions, "vllm-d3-flash"),
                        task("decision"),
                        timeout_ms,
                        fields(),
                    ),
                )),
                TaskFormError::InvalidRequest
            );
        }
        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Decisions, "vllm-d3-flash"),
                    task("decision"),
                    30_000,
                    TaskFields::Decisions {
                        state: json!([]),
                        questions: Map::from_iter([("route".into(), json!({"type": "rank"}))]),
                        images: Vec::new(),
                    },
                ),
            )),
            TaskFormError::InvalidNativeFields
        );
    }

    #[test]
    fn direct_native_builder_rejects_catalog_route_drift() {
        let temporary = TempDir::new().unwrap();
        let root = temporary.path();
        fs::create_dir_all(root).unwrap();
        fs::create_dir_all(root).unwrap();
        fs::write(
            root.join("llama-swap.yaml"),
            "models:\n  fixture-chat:\n    cmd: server\n",
        )
        .unwrap();
        fs::write(
            root.join("media-runtimes.json"),
            r#"{"schema_version":1,"profiles":[]}"#,
        )
        .unwrap();
        let decision_manifest = root.join("decision-runtimes.json");
        fs::write(
            &decision_manifest,
            r#"{"version":"1.0","profiles":[{"id":"fixture-decision","name":"Fixture","engine":"nagi","type":"local","device":"cpu","model":"fixture","entrypoint":"run.py"}]}"#,
        )
        .unwrap();
        let catalog = Catalog::load(root).unwrap();
        fs::write(
            &decision_manifest,
            r#"{"version":"1.0","profiles":[{"id":"fixture-decision","name":"Fixture","engine":"laya","type":"local","device":"cpu","model":"fixture","entrypoint":"run.py"}]}"#,
        )
        .unwrap();

        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Decisions, "fixture-decision"),
                    task("decision"),
                    30_000,
                    TaskFields::Decisions {
                        state: json!({"ready": true}),
                        questions: Map::from_iter([("route".into(), json!({"type": "rank"}))]),
                        images: Vec::new(),
                    },
                ),
            )),
            TaskFormError::ProfileTaskMismatch
        );
    }

    #[test]
    fn direct_native_embedding_builder_rejects_catalog_route_drift() {
        let (root, catalog) = embedding_catalog();
        fs::write(
            root.path().join("llama-swap.yaml"),
            "models:\n  fixture-embeddings:\n    cmd: llama-server --port 8080\n",
        )
        .unwrap();

        assert_eq!(
            direct_error(build_direct_native(
                &catalog,
                TaskFormDraft::new(
                    profile(super::super::catalog::Lane::Language, "fixture-embeddings"),
                    task("embeddings"),
                    30_000,
                    language_embedding_fields(),
                ),
            )),
            TaskFormError::ProfileTaskMismatch
        );
    }

    #[test]
    fn task_form_draft_debug_redacts_native_fields() {
        let secret = "private-native-prompt";
        let draft = TaskFormDraft::new(
            profile(super::super::catalog::Lane::Language, "fixture-embeddings"),
            task("embeddings"),
            30_000,
            TaskFields::LanguageEmbeddings {
                input: vec![secret.into()],
            },
        );
        let debug = format!("{draft:?}");
        assert!(!debug.contains(secret));
    }
}
