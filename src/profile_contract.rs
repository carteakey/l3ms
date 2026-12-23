//! Canonical resolved profile contract derived from `llama-swap.yaml`.
//!
//! Mirrors `maintenance/profile_resolver.py` bit-for-bit (schema v1, canonical
//! sorted JSON, and `sha256:<64-hex>` signature) so Python, Bash, and Rust
//! share one resolved profile identity without adding external crates.

use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};

use anyhow::{Context, Result};
use serde::Serialize;

pub const CONTRACT_SCHEMA_VERSION: u32 = 1;

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ResolvedEngine {
    pub binary: Option<String>,
    pub config: Option<String>,
    pub id: Option<String>,
    pub kind: String,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ResolvedWeights {
    pub loop_adapter: Option<String>,
    pub mmproj: Option<String>,
    pub pack: Option<String>,
    pub ple: Option<String>,
    pub primary: Option<String>,
    pub quant: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ResolvedDrafter {
    pub flags: BTreeMap<String, String>,
    pub kind: String,
    pub model: Option<String>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ResolvedKvContext {
    pub context_tokens: Option<u64>,
    pub flags: BTreeMap<String, String>,
    pub kv_type: Option<String>,
}

/// Field order is strictly alphabetical so compact serde_json serialization
/// matches Python's `json.dumps(..., sort_keys=True, separators=(",", ":"))`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct ProfileContract {
    pub drafter: ResolvedDrafter,
    pub engine: ResolvedEngine,
    pub env: BTreeMap<String, String>,
    pub id: String,
    pub kv_context: ResolvedKvContext,
    pub preload: bool,
    pub schema_version: u32,
    pub weights: ResolvedWeights,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ResolvedProfile {
    pub contract: ProfileContract,
    pub signature: String,
    pub config_path: Option<PathBuf>,
    pub unlisted: bool,
    pub disabled: bool,
}

impl ProfileContract {
    /// Canonical compact JSON with sorted keys (identical to Python resolver).
    pub fn canonical_json(&self) -> Result<String> {
        serde_json::to_string(self).context("failed to serialize profile contract")
    }

    /// `sha256:<64-hex>` signature of the canonical contract JSON.
    pub fn signature(&self) -> Result<String> {
        let json = self.canonical_json()?;
        Ok(format!("sha256:{}", sha256_hex(json.as_bytes())))
    }
}

/// Resolve all declared profiles from `<root>/llama-swap.yaml`.
pub fn resolve_all(root: &Path) -> Result<BTreeMap<String, ResolvedProfile>> {
    let yaml_path = root.join("llama-swap.yaml");
    let yaml = fs::read_to_string(&yaml_path)
        .with_context(|| format!("failed to read {}", yaml_path.display()))?;
    resolve_all_from_yaml(&yaml, root)
}

/// Resolve all declared profiles from raw `llama-swap.yaml` text.
pub fn resolve_all_from_yaml(yaml: &str, root: &Path) -> Result<BTreeMap<String, ResolvedProfile>> {
    let macros = crate::swap_yaml::parse_macros(yaml);
    let entries = crate::swap_yaml::parse_entries(yaml);
    let entry_envs = crate::swap_yaml::parse_entry_envs(yaml);
    let preloaded: HashSet<String> = crate::swap_yaml::startup_preload(yaml)
        .into_iter()
        .collect();

    let mut out = BTreeMap::new();
    for entry in entries {
        let yaml_env = entry_envs.get(&entry.id).cloned().unwrap_or_default();
        let resolved = resolve_entry(&entry, &yaml_env, &macros, &preloaded, root)?;
        out.insert(entry.id.clone(), resolved);
    }
    Ok(out)
}

fn resolve_entry(
    entry: &crate::swap_yaml::SwapYamlEntry,
    yaml_env: &[String],
    macros: &HashMap<String, String>,
    preloaded: &HashSet<String>,
    root: &Path,
) -> Result<ResolvedProfile> {
    let canon_cmd = expand_macros_canonical(&entry.cmd, macros);
    let tokens = tokenize_cmd(&canon_cmd);
    let (inline_env, cmd_tokens) = extract_inline_env_and_tokens(&tokens);

    let mut effective_env = BTreeMap::new();
    for pair in yaml_env {
        if let Some((k, v)) = pair.split_once('=') {
            effective_env.insert(k.to_owned(), v.to_owned());
        }
    }
    for (k, v) in inline_env {
        effective_env.insert(k, v);
    }

    let is_strata_cmd = cmd_tokens
        .windows(2)
        .any(|w| w[0] == "--engine" && w[1] == "strata");

    let mut engine_kind = "other".to_owned();
    let mut engine_binary: Option<String> = None;
    let mut engine_id: Option<String> = None;
    let mut config_canon: Option<String> = None;
    let mut config_path: Option<PathBuf> = None;
    let mut raw_cfg: Option<serde_json::Value> = None;
    let mut runtime_args: Vec<String> = Vec::new();

    let mut weights_flags = BTreeMap::new();
    let mut drafter_flags = BTreeMap::new();
    let mut kv_ctx_flags = BTreeMap::new();

    if is_strata_cmd {
        if let Some(cfg_pos) = cmd_tokens.iter().position(|t| t == "--config") {
            if let Some(raw_cfg_tok) = cmd_tokens.get(cfg_pos + 1) {
                config_canon = normalize_signature_path(raw_cfg_tok, Some(root));
                config_path = resolve_strata_config_path(raw_cfg_tok, macros, root);
                if let Some(ref p) = config_path {
                    let text = fs::read_to_string(p)
                        .with_context(|| format!("failed to read {}", p.display()))?;
                    raw_cfg = Some(
                        serde_json::from_str(&text)
                            .with_context(|| format!("invalid JSON in {}", p.display()))?,
                    );
                }
            }
        }
        if let Some(ref cfg) = raw_cfg {
            let exe_raw = cfg.get("exe").and_then(|v| v.as_str());
            engine_binary = exe_raw.and_then(|s| normalize_signature_path(s, Some(root)));
            engine_id = engine_binary.as_deref().and_then(build_name_from_binary);
            engine_kind = if engine_binary
                .as_deref()
                .and_then(|b| Path::new(b).file_name().and_then(|n| n.to_str()))
                == Some("strata-poly")
            {
                "polystrata".to_owned()
            } else {
                "strata".to_owned()
            };
            if let Some(env_obj) = cfg.get("env").and_then(|v| v.as_object()) {
                for (k, v) in env_obj {
                    let s = match v {
                        serde_json::Value::String(s) => s.clone(),
                        other => other.to_string(),
                    };
                    effective_env.insert(k.clone(), s);
                }
            }
            if let Some(arr) = cfg.get("args").and_then(|v| v.as_array()) {
                runtime_args = arr
                    .iter()
                    .map(|v| match v {
                        serde_json::Value::String(s) => s.clone(),
                        other => other.to_string(),
                    })
                    .collect();
            }
            let (w, d, kv) = parse_flag_map(&runtime_args, root, false);
            weights_flags = w;
            drafter_flags = d;
            kv_ctx_flags = kv;
            if let Some(mmproj) = cfg
                .get("vision")
                .and_then(|v| v.get("mmproj"))
                .and_then(|v| v.as_str())
            {
                if let Some(norm) = normalize_signature_path(mmproj, Some(root)) {
                    weights_flags.insert("--mmproj".to_owned(), norm);
                }
            }
        } else {
            engine_kind = if entry.cmd.to_ascii_lowercase().contains("polystrata") {
                "polystrata".to_owned()
            } else {
                "strata".to_owned()
            };
            let server_tok = cmd_tokens.iter().find(|t| t.ends_with("server.py"));
            engine_binary = server_tok.and_then(|s| normalize_signature_path(s, Some(root)));
            engine_id = engine_binary
                .as_deref()
                .and_then(build_name_from_binary)
                .or_else(|| Some(engine_kind.clone()));
        }
    } else if let Some(server_idx) = cmd_tokens
        .iter()
        .position(|t| Path::new(t).file_name().and_then(|n| n.to_str()) == Some("llama-server"))
    {
        engine_kind = "llama.cpp".to_owned();
        engine_binary = normalize_signature_path(&cmd_tokens[server_idx], Some(root));
        engine_id = engine_binary.as_deref().and_then(build_name_from_binary);
        runtime_args = cmd_tokens[server_idx + 1..].to_vec();
        let (w, d, kv) = parse_flag_map(&runtime_args, root, true);
        weights_flags = w;
        drafter_flags = d;
        kv_ctx_flags = kv;
    } else if let Some(first) = cmd_tokens.first() {
        let first_bin = Path::new(first)
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("");
        engine_binary = normalize_signature_path(first, Some(root));
        if first_bin.contains("audiocpp") {
            engine_kind = "audiocpp".to_owned();
            engine_id = engine_binary.as_deref().and_then(build_name_from_binary);
        } else if first_bin.contains("ace-server") {
            engine_kind = "acestep".to_owned();
            engine_id = engine_binary.as_deref().and_then(build_name_from_binary);
        } else if canon_cmd.contains("ComfyUI") {
            engine_kind = "comfyui".to_owned();
            engine_id = Some("ComfyUI".to_owned());
        } else if first_bin == "speech" {
            engine_kind = "speech.cpp".to_owned();
            engine_id = Some("speech.cpp".to_owned());
        } else {
            engine_kind = "other".to_owned();
            engine_id = Some(first_bin.to_owned());
        }
        runtime_args = cmd_tokens[1..].to_vec();
        let (w, d, kv) = parse_flag_map(&runtime_args, root, false);
        weights_flags = w;
        drafter_flags = d;
        kv_ctx_flags = kv;
        if let Some(ci) = cmd_tokens.iter().position(|t| t == "--config") {
            if let Some(raw_cfg_tok) = cmd_tokens.get(ci + 1) {
                config_canon = normalize_signature_path(raw_cfg_tok, Some(root));
            }
        }
    }

    let mut primary_weight = weights_flags
        .get("--native")
        .or_else(|| weights_flags.get("--model"))
        .or_else(|| weights_flags.get("--models"))
        .cloned();
    if primary_weight.is_none()
        && engine_kind == "speech.cpp"
        && runtime_args.first().map(String::as_str) == Some("serve")
    {
        if let Some(second) = runtime_args.get(1) {
            primary_weight = normalize_signature_path(second, Some(root));
        }
    }

    let ple_weight = weights_flags
        .get("--ple-gguf")
        .or_else(|| weights_flags.get("--ple"))
        .or_else(|| weights_flags.get("--ple-model"))
        .cloned();
    let pack_path = weights_flags.get("--pack").cloned();
    let mmproj_path = weights_flags.get("--mmproj").cloned();
    let loop_adapter = weights_flags.get("--loop-adapter").cloned();
    let quant = primary_weight.as_deref().and_then(infer_quant);

    let drafter_model = drafter_flags
        .get("--draft-model")
        .or_else(|| drafter_flags.get("--spec-draft-model"))
        .or_else(|| drafter_flags.get("--mtp"))
        .cloned();

    let drafter_kind = if let Some(v) = drafter_flags.get("--draft") {
        v.clone()
    } else if let Some(v) = raw_cfg
        .as_ref()
        .and_then(|c| c.get("drafting"))
        .and_then(|v| v.as_str())
        .filter(|s| !s.is_empty())
    {
        v.to_owned()
    } else if let Some(v) = drafter_flags.get("--spec-type") {
        v.clone()
    } else if drafter_flags.contains_key("--mtp") {
        "mtp".to_owned()
    } else if let Some(dm) = drafter_flags.get("--draft-model") {
        if dm.to_ascii_lowercase().contains("dflash") {
            "dflash2".to_owned()
        } else {
            "draft-model".to_owned()
        }
    } else if drafter_flags.contains_key("--lookup") || drafter_flags.contains_key("--window") {
        "lookup".to_owned()
    } else {
        "none".to_owned()
    };

    let context_tokens = kv_ctx_flags
        .get("--max-context")
        .or_else(|| kv_ctx_flags.get("--ctx-size"))
        .and_then(|s| s.parse::<u64>().ok());

    let kv_type = if let Some(v) = kv_ctx_flags.get("--kv") {
        Some(v.clone())
    } else if kv_ctx_flags.contains_key("--cache-type-k")
        || kv_ctx_flags.contains_key("--cache-type-v")
    {
        let ctk = kv_ctx_flags
            .get("--cache-type-k")
            .map(String::as_str)
            .unwrap_or("f16");
        let ctv = kv_ctx_flags
            .get("--cache-type-v")
            .map(String::as_str)
            .unwrap_or("f16");
        if ctk == ctv {
            Some(ctk.to_owned())
        } else {
            Some(format!("k:{ctk},v:{ctv}"))
        }
    } else {
        None
    };

    let contract = ProfileContract {
        drafter: ResolvedDrafter {
            flags: drafter_flags,
            kind: drafter_kind,
            model: drafter_model,
        },
        engine: ResolvedEngine {
            binary: engine_binary,
            config: config_canon,
            id: engine_id,
            kind: engine_kind,
        },
        env: effective_env,
        id: entry.id.clone(),
        kv_context: ResolvedKvContext {
            context_tokens,
            flags: kv_ctx_flags,
            kv_type,
        },
        preload: preloaded.contains(&entry.id),
        schema_version: CONTRACT_SCHEMA_VERSION,
        weights: ResolvedWeights {
            loop_adapter,
            mmproj: mmproj_path,
            pack: pack_path,
            ple: ple_weight,
            primary: primary_weight,
            quant,
        },
    };
    let signature = contract.signature()?;

    Ok(ResolvedProfile {
        contract,
        signature,
        config_path,
        unlisted: entry.unlisted,
        disabled: entry.disabled,
    })
}

fn expand_macros_canonical(text: &str, macros: &HashMap<String, String>) -> String {
    let mut out = text.to_owned();
    for (k, v) in macros {
        out = out.replace(&format!("${{{k}}}"), v);
    }
    out
}

fn expand_macros_for_fs(text: &str, macros: &HashMap<String, String>, root: &Path) -> String {
    let mut out = expand_macros_canonical(text, macros);
    out = out.replace("${env.L3MS_ROOT}", &root.to_string_lossy());
    if let Ok(home) = std::env::var("HOME") {
        out = out.replace("${env.HOME}", &home);
    }
    out
}

pub fn normalize_signature_path(raw: &str, root: Option<&Path>) -> Option<String> {
    let s = raw.trim();
    if s.is_empty() {
        return None;
    }
    if let Some((_, tail)) = s.split_once("/vendor/") {
        return Some(format!("vendor/{tail}"));
    }
    if s.starts_with("vendor/") {
        return Some(s.to_owned());
    }
    if let Some(rest) = s.strip_prefix("${env.L3MS_ROOT}/") {
        return Some(rest.to_owned());
    }
    if let Some(rest) = s.strip_prefix("${env.HOME}/") {
        return Some(format!("${{HOME}}/{rest}"));
    }
    if let Some(root) = root {
        let prefix = format!("{}/", root.to_string_lossy().trim_end_matches('/'));
        if let Some(rest) = s.strip_prefix(&prefix) {
            return Some(rest.to_owned());
        }
    }
    Some(s.to_owned())
}

fn build_name_from_binary(binary: &str) -> Option<String> {
    if binary.is_empty() {
        return None;
    }
    let path = Path::new(binary);
    let name = path.file_name()?.to_str()?;
    let parts: Vec<&str> = path
        .components()
        .filter_map(|c| c.as_os_str().to_str())
        .collect();
    let vendor = if let Some(pos) = parts.iter().position(|&p| p == "vendor") {
        parts
            .get(pos + 1)
            .copied()
            .or_else(|| {
                path.parent()
                    .and_then(|p| p.file_name())
                    .and_then(|n| n.to_str())
            })
            .unwrap_or(name)
    } else {
        path.parent()
            .and_then(|p| p.file_name())
            .and_then(|n| n.to_str())
            .unwrap_or(name)
    };
    if name == "llama-server" {
        Some(vendor.to_owned())
    } else {
        Some(format!("{vendor}-{name}"))
    }
}

pub fn infer_quant(path_or_name: &str) -> Option<String> {
    let file_name = Path::new(path_or_name)
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or(path_or_name);
    infer_quant_in_str(file_name).or_else(|| infer_quant_in_str(path_or_name))
}

fn infer_quant_in_str(text: &str) -> Option<String> {
    let tokens: Vec<String> = text
        .split(['-', '/', '.'])
        .filter(|t| !t.is_empty())
        .map(|t| t.to_ascii_uppercase())
        .collect();
    for i in 0..tokens.len() {
        if tokens[i] == "UD" {
            if let Some(next) = tokens.get(i + 1) {
                if is_quant_atom(next) {
                    return Some(format!("UD-{next}"));
                }
            }
        }
        if is_quant_atom(&tokens[i]) {
            return Some(tokens[i].clone());
        }
    }
    None
}

fn is_quant_atom(tok: &str) -> bool {
    if matches!(tok, "MXFP4" | "NVFP4" | "BF16" | "F16" | "FP8") {
        return true;
    }
    let rest = if let Some(r) = tok.strip_prefix("IQ") {
        r
    } else if let Some(r) = tok.strip_prefix('Q') {
        r
    } else {
        return false;
    };
    let Some((digits, suffix)) = rest.split_once('_') else {
        return false;
    };
    !digits.is_empty()
        && digits.bytes().all(|b| b.is_ascii_digit())
        && !suffix.is_empty()
        && suffix
            .bytes()
            .all(|b| b.is_ascii_uppercase() || b.is_ascii_digit() || b == b'_')
}

fn resolve_strata_config_path(
    config_raw: &str,
    macros: &HashMap<String, String>,
    root: &Path,
) -> Option<PathBuf> {
    let expanded = PathBuf::from(expand_macros_for_fs(config_raw, macros, root));
    if expanded.is_file() {
        return Some(expanded);
    }
    let tracked = root
        .join("maintenance")
        .join("configs")
        .join("strata")
        .join(expanded.file_name()?);
    tracked.is_file().then_some(tracked)
}

fn tokenize_cmd(cmd: &str) -> Vec<String> {
    let cleaned: String = cmd
        .lines()
        .filter(|line| !line.trim_start().starts_with('#'))
        .collect::<Vec<_>>()
        .join("\n");
    let trimmed = cleaned.trim();
    if trimmed.is_empty() {
        return Vec::new();
    }
    shell_words::split(trimmed)
        .unwrap_or_else(|_| trimmed.split_whitespace().map(str::to_owned).collect())
}

fn extract_inline_env_and_tokens(tokens: &[String]) -> (BTreeMap<String, String>, Vec<String>) {
    let mut env_map = BTreeMap::new();
    let mut idx = 0;
    while idx < tokens.len() {
        match tokens[idx].as_str() {
            "env" => {
                idx += 1;
                while idx < tokens.len() && !tokens[idx].starts_with('-') {
                    if let Some((k, v)) = tokens[idx].split_once('=') {
                        env_map.insert(k.to_owned(), v.to_owned());
                        idx += 1;
                    } else {
                        break;
                    }
                }
            }
            "taskset" => {
                idx += 1;
                if matches!(
                    tokens.get(idx).map(String::as_str),
                    Some("-c" | "--cpu-list")
                ) {
                    idx = (idx + 2).min(tokens.len());
                }
            }
            _ => break,
        }
    }
    (env_map, tokens[idx..].to_vec())
}

fn canonical_llama_flag(tok: &str) -> &str {
    match tok {
        "-m" => "--model",
        "-c" => "--ctx-size",
        "-ctk" => "--cache-type-k",
        "-ctv" => "--cache-type-v",
        "-fa" => "--flash-attn",
        "-ngl" => "--n-gpu-layers",
        "-ncmoe" => "--n-cpu-moe",
        "-b" => "--batch-size",
        "-ub" => "--ubatch-size",
        "-t" => "--threads",
        "-nkvo" => "--no-kv-offload",
        other => other,
    }
}

fn parse_flag_map(
    args: &[String],
    root: &Path,
    is_llama: bool,
) -> (
    BTreeMap<String, String>,
    BTreeMap<String, String>,
    BTreeMap<String, String>,
) {
    let mut weights = BTreeMap::new();
    let mut drafter = BTreeMap::new();
    let mut kv_ctx = BTreeMap::new();

    let mut i = 0;
    while i < args.len() {
        let tok = if is_llama {
            canonical_llama_flag(&args[i])
        } else {
            args[i].as_str()
        };
        if matches!(
            tok,
            "--kv-grow"
                | "--vram-pool"
                | "--loop-bf16"
                | "--lock-experts"
                | "--cpu-moe"
                | "--vision"
                | "--mmproj-offload"
                | "--no-mmproj-offload"
                | "--kv-offload"
                | "--no-kv-offload"
                | "--mmap"
                | "--no-mmap"
                | "--mlock"
        ) {
            kv_ctx.insert(tok.to_owned(), "true".to_owned());
            i += 1;
            continue;
        }
        if matches!(
            tok,
            "--model"
                | "--native"
                | "--native-dense-gguf"
                | "--ple"
                | "--ple-gguf"
                | "--ple-model"
                | "--pack"
                | "--mmproj"
                | "--loop-adapter"
                | "--models"
        ) && i + 1 < args.len()
        {
            if let Some(val) = normalize_signature_path(&args[i + 1], Some(root)) {
                weights.insert(tok.to_owned(), val);
            }
            i += 2;
            continue;
        }
        if matches!(
            tok,
            "--draft"
                | "--draft-model"
                | "--draft-fallback"
                | "--mtp"
                | "--mtp-draft-vocab"
                | "--spec"
                | "--spec-min-p"
                | "--draft-conf"
                | "--draft-tap"
                | "--window"
                | "--lookup"
                | "--spec-type"
                | "--spec-draft-model"
                | "--spec-draft-n-max"
                | "--spec-draft-n-min"
                | "--spec-ngram-mod-n-match"
                | "--spec-ngram-mod-n-min"
                | "--spec-ngram-mod-n-max"
        ) && i + 1 < args.len()
        {
            let val = if matches!(
                tok,
                "--draft-model" | "--mtp" | "--mtp-draft-vocab" | "--spec-draft-model"
            ) {
                normalize_signature_path(&args[i + 1], Some(root))
            } else {
                Some(args[i + 1].clone())
            };
            if let Some(val) = val {
                drafter.insert(tok.to_owned(), val);
            }
            i += 2;
            continue;
        }
        if matches!(
            tok,
            "--ctx-size"
                | "--max-context"
                | "--kv"
                | "--kv-resident"
                | "--vram-reserve-mib"
                | "--pcie-frac"
                | "--expert-cache"
                | "--prefill"
                | "--prompt-batch"
                | "--loop-passes"
                | "--loop-coda"
                | "--cache-type-k"
                | "--cache-type-v"
                | "--flash-attn"
                | "--fit"
                | "--fit-ctx"
                | "--fit-target"
                | "--n-gpu-layers"
                | "--n-cpu-moe"
                | "--moe-cache-mib"
                | "--moe-cache-cpu-share"
                | "--load-mode"
                | "--lazy-mode"
                | "--parallel"
                | "--batch-size"
                | "--ubatch-size"
        ) && i + 1 < args.len()
        {
            kv_ctx.insert(tok.to_owned(), args[i + 1].clone());
            i += 2;
            continue;
        }
        i += 1;
    }

    (weights, drafter, kv_ctx)
}

/// FIPS 180-4 SHA-256 hex digest with zero external dependencies (`--locked` safe).
fn sha256_hex(data: &[u8]) -> String {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
        0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
        0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
        0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
        0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
        0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];
    let mut h: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
        0x5be0cd19,
    ];
    let bit_len = (data.len() as u64) * 8;
    let mut msg = data.to_vec();
    msg.push(0x80);
    while (msg.len() % 64) != 56 {
        msg.push(0);
    }
    msg.extend_from_slice(&bit_len.to_be_bytes());

    for chunk in msg.chunks_exact(64) {
        let mut w = [0u32; 64];
        for (i, word) in chunk.chunks_exact(4).enumerate() {
            w[i] = u32::from_be_bytes([word[0], word[1], word[2], word[3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let temp1 = hh
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let temp2 = s0.wrapping_add(maj);

            hh = g;
            g = f;
            f = e;
            e = d.wrapping_add(temp1);
            d = c;
            c = b;
            b = a;
            a = temp1.wrapping_add(temp2);
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
        h[5] = h[5].wrapping_add(f);
        h[6] = h[6].wrapping_add(g);
        h[7] = h[7].wrapping_add(hh);
    }

    let mut out = String::with_capacity(64);
    for word in h {
        out.push_str(&format!("{word:08x}"));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sha256_matches_nist_vectors() {
        assert_eq!(
            sha256_hex(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
        assert_eq!(
            sha256_hex(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert_eq!(
            sha256_hex(b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"),
            "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
        );
    }

    #[test]
    fn resolves_primary_qwen4_and_fallback_distinctly() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"));
        let profiles = resolve_all(root).expect("resolve llama-swap.yaml");
        let primary = &profiles["qwen4-35b-a3b"];
        let fallback = &profiles["qwen4-35b-a3b-q4"];

        assert_eq!(
            primary.contract.engine.id.as_deref(),
            Some("strata-q4-next-strata")
        );
        assert_eq!(primary.contract.weights.quant.as_deref(), Some("IQ3_XXS"));
        assert_eq!(primary.contract.drafter.kind, "dflash2");
        assert!(primary.contract.preload);

        assert_eq!(
            fallback.contract.engine.id.as_deref(),
            Some("strata-q4-next-strata")
        );
        assert_eq!(
            fallback.contract.weights.quant.as_deref(),
            Some("UD-Q4_K_XL")
        );
        assert_eq!(fallback.contract.drafter.kind, "mtp");
        assert!(!fallback.contract.preload);

        assert_ne!(primary.signature, fallback.signature);
    }

    #[test]
    fn same_id_recipe_change_changes_signature() {
        let temp = tempfile::tempdir().unwrap();
        let base_yaml = r#"
macros:
  "llama_server": "${env.L3MS_ROOT}/vendor/llama.cpp-master/build/bin/llama-server"
models:
  "demo":
    cmd: |
      ${llama_server}
      -m /mnt/dev/models/demo-UD-Q4_K_XL.gguf
      -c 65536 -ctk q8_0 -ctv q8_0
      --spec-type draft-mtp --spec-draft-n-max 2
hooks:
  on_startup:
    preload:
      - "demo"
"#;
        let changed_quant = base_yaml.replace("UD-Q4_K_XL", "IQ3_XXS");
        let changed_drafter = base_yaml.replace("--spec-type draft-mtp --spec-draft-n-max 2", "");
        let changed_preload = base_yaml.replace("- \"demo\"", "- \"other\"");
        let changed_offload = base_yaml.replace("-c 65536", "-c 65536 --mmproj-offload");

        let s_base = resolve_all_from_yaml(base_yaml, temp.path()).unwrap()["demo"]
            .signature
            .clone();
        let s_quant = resolve_all_from_yaml(&changed_quant, temp.path()).unwrap()["demo"]
            .signature
            .clone();
        let s_drafter = resolve_all_from_yaml(&changed_drafter, temp.path()).unwrap()["demo"]
            .signature
            .clone();
        let s_preload = resolve_all_from_yaml(&changed_preload, temp.path()).unwrap()["demo"]
            .signature
            .clone();
        let s_offload = resolve_all_from_yaml(&changed_offload, temp.path()).unwrap()["demo"]
            .signature
            .clone();

        assert_ne!(s_base, s_quant);
        assert_ne!(s_base, s_drafter);
        assert_ne!(s_base, s_preload);
        assert_ne!(s_base, s_offload);
    }

    #[test]
    fn rust_signatures_match_dashboard_meta_bit_for_bit() {
        let root = Path::new(env!("CARGO_MANIFEST_DIR"));
        let profiles = resolve_all(root).expect("resolve llama-swap.yaml");
        let meta_text = fs::read_to_string(root.join("docs/dashboard-meta.json"))
            .expect("read docs/dashboard-meta.json");
        let meta: serde_json::Value =
            serde_json::from_str(&meta_text).expect("parse docs/dashboard-meta.json");
        let models = meta["models"]
            .as_object()
            .expect("dashboard-meta.json models map");
        assert!(!models.is_empty());
        for (id, display) in models {
            let expected = display["profileSignature"]
                .as_str()
                .unwrap_or_else(|| panic!("missing profileSignature for {id}"));
            let actual = &profiles
                .get(id)
                .unwrap_or_else(|| panic!("missing resolved profile for {id}"))
                .signature;
            assert_eq!(
                actual, expected,
                "Rust and Python profileSignature diverged for {id}"
            );
        }
    }
}
