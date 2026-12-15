"""Unit tests for L3MS serving config and model inventory guardrails."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


audit_models = _load_module(
    "audit_models",
    ROOT / ".agents/skills/model-inventory-manager/scripts/audit_models.py",
)
check_serving = _load_module(
    "check_serving_configs",
    ROOT / "maintenance/check-serving-configs.py",
)


class AuditModelsShardProtectionTests(unittest.TestCase):
    def test_multi_shard_gguf_siblings_are_marked_served(self) -> None:
        served = {"/mnt/dev/models/unsloth/UD-IQ2_XS/Qwen3.8-UD-IQ2_XS-00001-of-00003.gguf"}
        keys = {audit_models.shard_group_key(p) for p in served}
        keys.discard(None)

        shard2 = "/mnt/dev/models/unsloth/UD-IQ2_XS/Qwen3.8-UD-IQ2_XS-00002-of-00003.gguf"
        shard3 = "/mnt/dev/models/unsloth/UD-IQ2_XS/Qwen3.8-UD-IQ2_XS-00003-of-00003.gguf"
        unrelated = "/mnt/dev/models/unsloth/Other-00002-of-00003.gguf"

        self.assertTrue(audit_models.is_path_served(shard2, shard2, served, keys))
        self.assertTrue(audit_models.is_path_served(shard3, shard3, served, keys))
        self.assertFalse(audit_models.is_path_served(unrelated, unrelated, served, keys))

    def test_scan_roots_include_mnt_media_not_stale_run_media(self) -> None:
        roots = [str(p) for p in audit_models.SCAN_ROOTS]
        self.assertIn("/mnt/media/models", roots)
        self.assertIn("/mnt/dev/models", roots)
        self.assertNotIn("/run/media/kchauhan/Games/models", roots)


class ServingConfigValidatorTests(unittest.TestCase):
    def test_repo_llama_swap_passes_invariants(self) -> None:
        errors = check_serving.validate_configs(root=ROOT, local_paths=False)
        self.assertEqual(errors, [])

    def test_missing_host_and_allowed_hosts_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            cfg = troot / "strata.json"
            cfg.write_text(json.dumps({"args": []}), encoding="utf-8")
            (troot / "llama-swap.yaml").write_text(
                'macros:\n'
                '  "inference_port": "8089"\n'
                'models:\n'
                '  "broken-tier":\n'
                '    proxy: http://127.0.0.1:${inference_port}\n'
                '    cmd: |\n'
                f'      python server.py --engine strata --config {cfg}\n'
                '      --port ${inference_port}\n',
                encoding="utf-8",
            )
            errors = check_serving.validate_configs(root=troot, local_paths=False)
            joined = "\n".join(errors)
            self.assertIn("--host 0.0.0.0", joined)
            self.assertIn("allowed_hosts", joined)

    def test_aliases_and_co_resident_group_valid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / "llama-swap.yaml").write_text(
                'macros:\n'
                '  "inference_port": "8089"\n'
                '  "ecores": "12-15"\n'
                'models:\n'
                '  "primary-llm":\n'
                '    aliases:\n'
                '      - "fast"\n'
                '      - "default"\n'
                '    proxy: http://127.0.0.1:${inference_port}\n'
                '    cmd: |\n'
                '      llama-server --host 0.0.0.0 --port ${inference_port}\n'
                '  "embed-util":\n'
                '    cmd: |\n'
                '      taskset -c ${ecores} llama-server --embedding --host 0.0.0.0 --port ${PORT}\n'
                'groups:\n'
                '  co-resident:\n'
                '    swap: false\n'
                '    exclusive: false\n'
                '    members:\n'
                '      - "embed-util"\n',
                encoding="utf-8",
            )
            errors = check_serving.validate_configs(root=troot, local_paths=False)
            self.assertEqual(errors, [])

    def test_duplicate_alias_and_collision_and_bad_group_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / "llama-swap.yaml").write_text(
                'macros:\n'
                '  "inference_port": "8089"\n'
                'models:\n'
                '  "model-a":\n'
                '    aliases:\n'
                '      - "shared-alias"\n'
                '      - "model-b"\n'
                '    proxy: http://127.0.0.1:${inference_port}\n'
                '    cmd: |\n'
                '      llama-server --host 0.0.0.0 --port ${inference_port}\n'
                '  "model-b":\n'
                '    aliases:\n'
                '      - "shared-alias"\n'
                '    proxy: http://127.0.0.1:${inference_port}\n'
                '    cmd: |\n'
                '      llama-server --host 0.0.0.0 --port ${inference_port}\n'
                'groups:\n'
                '  co-resident:\n'
                '    swap: false\n'
                '    exclusive: false\n'
                '    members:\n'
                '      - "model-b"\n'
                '      - "shared-alias"\n'
                '      - "ghost-model"\n',
                encoding="utf-8",
            )
            errors = check_serving.validate_configs(root=troot, local_paths=False)
            joined = "\n".join(errors)
            self.assertIn("collides with existing model ID", joined)
            self.assertIn("duplicate alias 'shared-alias'", joined)
            self.assertIn("non-exclusive member 'model-b' must not bind shared ${inference_port}", joined)
            self.assertIn("member 'shared-alias' is an alias", joined)
            self.assertIn("unknown member 'ghost-model'", joined)


class ScriptManifestTests(unittest.TestCase):
    def test_repo_script_manifest_is_valid(self) -> None:
        self.assertEqual(check_serving.validate_script_manifest(root=ROOT), [])

    def test_rejects_unclassified_and_misplaced_scripts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / "bench-models" / "experimental").mkdir(parents=True)
            (troot / "maintenance").mkdir(parents=True)
            (troot / "bench-models" / "bench-exp-misplaced.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            (troot / "bench-models" / "bench-unclassified.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            (troot / "maintenance" / "scripts-manifest.json").write_text(
                json.dumps({
                    "schema_version": 1,
                    "scripts": [
                        {
                            "path": "bench-models/bench-exp-misplaced.sh",
                            "area": "bench-models",
                            "status": "experimental",
                        },
                    ],
                }),
                encoding="utf-8",
            )
            errors = check_serving.validate_script_manifest(root=troot, check_syntax=False)
            joined = "\n".join(errors)
            self.assertIn("requires directory bench-models/experimental/", joined)
            self.assertIn("bench-models/bench-unclassified.sh: unclassified script", joined)

    def test_enforces_supported_invariants_and_exempts_experimental(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / "bench-models" / "experimental").mkdir(parents=True)
            (troot / "maintenance" / "experimental").mkdir(parents=True)
            (troot / "bench-models" / "bench-bad.sh").write_text(
                "#!/usr/bin/env bash\n"
                "systemctl --user stop llama-swap.service\n"
                "if then\n",
                encoding="utf-8",
            )
            (troot / "bench-models" / "experimental" / "bench-legacy.sh").write_text(
                "#!/usr/bin/env bash\n"
                "systemctl --user stop llama-swap.service\n",
                encoding="utf-8",
            )
            (troot / "maintenance" / "ops-bad.sh").write_text(
                "#!/usr/bin/env bash\n"
                "systemctl --user stop llama-swap.service\n",
                encoding="utf-8",
            )
            (troot / "maintenance" / "scripts-manifest.json").write_text(
                json.dumps({
                    "schema_version": 1,
                    "scripts": [
                        {
                            "path": "bench-models/bench-bad.sh",
                            "area": "bench-models",
                            "status": "supported",
                            "bench_env": True,
                            "heavy_slot": True,
                        },
                        {
                            "path": "bench-models/experimental/bench-legacy.sh",
                            "area": "bench-models",
                            "status": "experimental",
                        },
                        {
                            "path": "maintenance/ops-bad.sh",
                            "area": "maintenance",
                            "status": "supported",
                        },
                    ],
                }),
                encoding="utf-8",
            )
            errors = check_serving.validate_script_manifest(root=troot, check_syntax=True)
            joined = "\n".join(errors)
            self.assertIn("bench-models/bench-bad.sh: failed bash -n", joined)
            self.assertIn("must source bench-env.sh", joined)
            self.assertIn("heavy_slot=true script must call require_heavy_slot", joined)
            self.assertIn("must use require_router_down", joined)
            self.assertIn("maintenance/ops-bad.sh: supported maintenance script must not stop/start llama-swap.service directly", joined)
            self.assertNotIn("bench-legacy.sh", joined)

    def test_tracks_maintained_maintenance_subdirs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            (troot / "maintenance" / "colab").mkdir(parents=True)
            (troot / "maintenance" / "colab" / "job.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            (troot / "maintenance" / "colab" / "unclassified.sh").write_text("#!/usr/bin/env bash\n", encoding="utf-8")
            (troot / "maintenance" / "scripts-manifest.json").write_text(
                json.dumps({
                    "schema_version": 1,
                    "scripts": [
                        {
                            "path": "maintenance/colab/job.sh",
                            "area": "maintenance",
                            "status": "supported",
                        },
                    ],
                }),
                encoding="utf-8",
            )
            errors = check_serving.validate_script_manifest(root=troot, check_syntax=True)
            self.assertEqual(
                errors,
                ["maintenance/colab/unclassified.sh: unclassified script missing from maintenance/scripts-manifest.json"],
            )


if __name__ == "__main__":
    unittest.main()


gen_schema = _load_module("gen_serve_schema", ROOT / "maintenance/gen-serve-schema.py")


class ServeSchemaTests(unittest.TestCase):
    LLAMA_HELP = (
        "----- common params -----\n\n"
        "-c,    --ctx-size N                     size of the prompt context (default: 0, 0 = loaded from model)\n"
        "                                        (env: LLAMA_ARG_CTX_SIZE)\n"
        "-fa,   --flash-attn [on|off|auto]       set Flash Attention use (default: 'auto')\n"
        "-ctk,  --cache-type-k TYPE              KV cache data type for K\n"
        "                                        allowed values: f16, q8_0, q4_0\n"
        "                                        (default: f16)\n"
        "--jinja, --no-jinja                     use jinja (default: enabled)\n"
        "-fitt, --fit-target MiB0,MiB1,MiB2,...  target margin per device\n"
        "-lm,   --load-mode MODE                 model loading mode (default: auto)\n"
        "                                        - auto: mmap, unless a device does not support it\n"
        "                                        - mlock: force system to keep model in RAM\n"
        "--temp, --temperature N                 temperature (default: 0.80)\n"
    )

    def test_llama_help_parses_aliases_kinds_choices_and_defaults(self) -> None:
        flags = {f["flags"][-1]: f for f in gen_schema.parse_llama_help(self.LLAMA_HELP)}
        self.assertEqual(flags["--ctx-size"]["flags"], ["-c", "--ctx-size"])
        self.assertEqual((flags["--ctx-size"]["kind"], flags["--ctx-size"]["default"]), ("int", "0"))
        self.assertEqual(flags["--ctx-size"]["env"], "LLAMA_ARG_CTX_SIZE")
        self.assertEqual(flags["--flash-attn"]["choices"], ["on", "off", "auto"])
        self.assertEqual(flags["--cache-type-k"]["choices"], ["f16", "q8_0", "q4_0"])
        self.assertEqual((flags["--jinja"]["kind"], flags["--jinja"]["negations"]), ("toggle", ["--no-jinja"]))
        self.assertEqual(flags["--fit-target"]["choices"], [])
        self.assertEqual(flags["--load-mode"]["choices"], ["auto", "mlock"])
        self.assertEqual(flags["--temperature"]["kind"], "float")

    def test_strata_help_merges_repeated_flags_and_keeps_placeholders_out(self) -> None:
        text = (
            "  --kv fp16|int8       KV storage (default fp16)\n"
            "  --kv k8v4            hybrid INT8 K + Q4_0 V\n"
            "  --kv-grow            grow the K/V. Default: the whole --max-context\n"
            "  --max-context N      KV/state capacity (default 4096)\n"
            "  --pack DIR           the pack directory\n"
        )
        flags = {f["flags"][0]: f for f in gen_schema.parse_strata_help(text)}
        self.assertEqual(flags["--kv"]["choices"], ["fp16", "int8", "k8v4"])
        self.assertEqual(flags["--kv"]["default"], "fp16")
        self.assertIsNone(flags["--kv-grow"]["default"])
        self.assertEqual(flags["--max-context"]["default"], "4096")
        self.assertEqual(flags["--pack"]["kind"], "path")
        single = gen_schema.parse_strata_help("  --kv fmt             storage format\n")
        self.assertEqual(single[0]["choices"], [])

    def test_flag_check_rejects_unknown_flags_and_bad_values(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "schemas" / "serve").mkdir(parents=True)
            (root / "vendor" / "eng").mkdir(parents=True)
            schema = {"engine": "llama.cpp", "build": "llama.cpp-x", "flags": [
                {"flags": ["-c", "--ctx-size"], "negations": [], "kind": "int", "choices": []},
                {"flags": ["-ctk"], "negations": [], "kind": "enum", "choices": ["f16", "q8_0"]},
                {"flags": ["--spec-type"], "negations": [], "kind": "enum", "choices": ["none", "draft-mtp", "ngram-mod"]},
            ]}
            (root / "schemas/serve/llama.cpp-x.json").write_text(json.dumps(schema))
            (root / "schemas/serve/strata-x-strata.json").write_text(json.dumps({
                "engine": "strata", "build": "strata-x-strata",
                "flags": [{"flags": ["--kv"], "negations": [], "kind": "enum", "choices": ["k8v4", "fp8"]}]}))
            (root / "schemas/serve/overlay.json").write_text(json.dumps({
                "strata": [{"flag": "--mtp", "kind": "path"}],
                "strata_env": [{"name": "STRATA_HC_Q8", "kind": "enum", "choices": ["1", "0"]}]}))
            config = root / "vendor/eng/cfg.json"
            config.write_text(json.dumps({"exe": f"{root}/vendor/strata-x/strata",
                                          "args": ["--kv", "q9", "--mtp", "/m", "--bogus"],
                                          "env": {"STRATA_HC_Q8": "2"}}))
            server = f"{root}/vendor/llama.cpp-x/build/bin/llama-server"
            models = {
                "good": {"cmd": f"{server} -c 4096 -ctk q8_0 --spec-type ngram-mod,draft-mtp"},
                "typo": {"cmd": f"{server} --ctx-szie 4096 -ctk q9_0"},
                "strata": {"cmd": f"python server.py --config {config}"},
            }
            errors = check_serving.validate_flags(root, {}, models)
        self.assertFalse([e for e in errors if "[good]" in e], errors)
        self.assertIn("llama-swap.yaml [typo]: --ctx-szie is not a flag of llama.cpp-x", errors)
        self.assertTrue(any("[typo]: -ctk 'q9_0'" in e for e in errors), errors)
        self.assertTrue(any("--kv 'q9'" in e for e in errors), errors)
        self.assertTrue(any("--bogus is not a flag" in e for e in errors), errors)
        self.assertTrue(any("STRATA_HC_Q8 '2'" in e for e in errors), errors)
        self.assertFalse(any("--mtp" in e for e in errors), errors)


class ResolvedProfileContractTests(unittest.TestCase):
    def test_repo_resolved_profiles_and_dashboard_pass(self) -> None:
        errors = check_serving.validate_resolved_profiles(root=ROOT, local_paths=False)
        self.assertEqual(errors, [])

    def test_unknown_preload_and_vendor_mirror_drift_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            live_dir = troot / "vendor" / "strata-x"
            mirror_dir = troot / "maintenance" / "configs" / "strata"
            live_dir.mkdir(parents=True)
            mirror_dir.mkdir(parents=True)

            live_cfg = {
                "exe": f"{troot}/vendor/strata-x/strata",
                "args": ["--native", "/mnt/dev/models/demo-IQ3_XXS.gguf", "--kv", "k8v4", "--max-context", "131072"],
                "env": {"STRATA_GR_NORM_FAST": "1"},
            }
            mirror_cfg = dict(live_cfg, env={"STRATA_GR_NORM_FAST": "0"})
            (live_dir / "demo.json").write_text(json.dumps(live_cfg), encoding="utf-8")
            (mirror_dir / "demo.json").write_text(json.dumps(mirror_cfg), encoding="utf-8")
            (troot / "llama-swap.yaml").write_text(
                'macros:\n'
                '  "inference_port": "8089"\n'
                '  "demo_cfg": "${env.L3MS_ROOT}/vendor/strata-x/demo.json"\n'
                'models:\n'
                '  "demo":\n'
                '    proxy: http://127.0.0.1:${inference_port}\n'
                '    cmd: |\n'
                '      python server.py --engine strata --config ${demo_cfg} --host 0.0.0.0 --port ${inference_port}\n'
                'hooks:\n'
                '  on_startup:\n'
                '    preload:\n'
                '      - "nonexistent-preload"\n',
                encoding="utf-8",
            )
            errors = check_serving.validate_resolved_profiles(root=troot, local_paths=True)
            joined = "\n".join(errors)
            self.assertIn("unknown model 'nonexistent-preload'", joined)
            self.assertIn("drifted from tracked mirror", joined)

    def test_qwen4_kld_harness_resolves_served_and_q4_fallback_distinctly(self) -> None:
        env = dict(os.environ, RESOLVE_ONLY="1")
        served = subprocess.run(
            ["bash", str(ROOT / "bench-models" / "qwen4-strata-kld.sh"), "served"],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        ).stdout
        fallback = subprocess.run(
            ["bash", str(ROOT / "bench-models" / "qwen4-strata-kld.sh"), "q4-fallback"],
            capture_output=True,
            text=True,
            check=True,
            env=env,
        ).stdout

        self.assertIn("profile=qwen4-35b-a3b\n", served)
        self.assertIn("config=vendor/strata-q4-next/strata-qwen4-35b-a3b-iq3xxs-df2-k8v4.json\n", served)
        self.assertIn("quant=IQ3_XXS\n", served)
        self.assertIn("drafter=dflash2\n", served)
        self.assertNotIn("strata-qwen4-35b-a3b.json", served)

        self.assertIn("profile=qwen4-35b-a3b-q4\n", fallback)
        self.assertIn("label=strata-q4-fallback\n", fallback)
        self.assertIn("config=vendor/strata-q4/strata-qwen4-35b-a3b.json\n", fallback)
        self.assertIn("quant=UD-Q4_K_XL\n", fallback)
        self.assertIn("drafter=mtp\n", fallback)
