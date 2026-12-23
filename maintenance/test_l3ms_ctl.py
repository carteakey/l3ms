#!/usr/bin/env python3
"""Mocked lifecycle tests for maintenance/l3ms-ctl.sh.

The real script is executed, but systemctl, ss, nvidia-smi, and curl are
replaced with fixtures. These tests never contact the host's systemd user bus,
router, or GPU.
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "maintenance" / "l3ms-ctl.sh"


FAKE_SYSTEMCTL = r'''#!/usr/bin/env python3
import os
from pathlib import Path
import shlex
import sys

state = Path(os.environ["FAKE_STATE_DIR"])
command_log = Path(os.environ["FAKE_COMMAND_LOG"])
args = sys.argv[1:]
with command_log.open("a", encoding="utf-8") as handle:
    handle.write(shlex.join(args) + "\n")

def read(name, default=""):
    path = state / name
    return path.read_text(encoding="utf-8") if path.exists() else default

def write(name, value):
    (state / name).write_text(value, encoding="utf-8")

if not args or args[0] != "--user" or len(args) < 2:
    sys.exit(2)
action = args[1]
if action == "is-active":
    value = read("active", "inactive")
    print(value)
    sys.exit(0 if value == "active" else 1)
if action == "is-enabled":
    value = read("enabled", "enabled")
    print(value)
    sys.exit(0 if value == "enabled" else 1)
if action == "show":
    prop = args[args.index("-p") + 1]
    if prop == "KillMode":
        print(read("killmode", "control-group"))
    elif prop == "Environment":
        print("L3MS_ROOT=/fake/l3ms LLAMA_SWAP_API_KEY=fake-secret")
    sys.exit(0)
if action in {"stop", "mask", "unmask", "reset-failed", "start", "restart"}:
    fail_actions = set(os.environ.get("FAKE_FAIL_ACTION", "").split(","))
    if action in fail_actions:
        sys.exit(1)
    if action == "stop":
        write("active", "inactive")
        if os.environ.get("FAKE_KEEP_LISTENERS") != "1":
            write("listeners", "")
    elif action == "mask":
        write("enabled", "masked")
    elif action == "unmask":
        write("enabled", "enabled")
    elif action in {"start", "restart"}:
        write("active", "active")
    sys.exit(0)
sys.exit(2)
'''

FAKE_SS = r'''#!/usr/bin/env python3
import os
from pathlib import Path
import sys
if os.environ.get("FAKE_SS_FAIL") == "1":
    print("fake ss failure", file=sys.stderr)
    sys.exit(1)
state = Path(os.environ["FAKE_STATE_DIR"])
path = state / "listeners"
if path.exists():
    print(path.read_text(encoding="utf-8"), end="")
'''

FAKE_NVIDIA_SMI = r'''#!/usr/bin/env python3
import os
import sys
if os.environ.get("FAKE_GPU_FAIL") == "1":
    print("fake nvidia-smi failure", file=sys.stderr)
    sys.exit(1)
output = os.environ.get("FAKE_GPU_OUTPUT", "")
if output:
    print(output)
'''

FAKE_CURL = r'''#!/usr/bin/env python3
import os
from pathlib import Path
import shlex
import sys
state = Path(os.environ["FAKE_STATE_DIR"])
log = Path(os.environ["FAKE_COMMAND_LOG"])
with log.open("a", encoding="utf-8") as handle:
    handle.write("curl " + shlex.join(sys.argv[1:]) + "\n")
count_path = state / "curl_count"
count = int(count_path.read_text(encoding="utf-8")) if count_path.exists() else 0
count += 1
count_path.write_text(str(count), encoding="utf-8")
fail_times = int(os.environ.get("FAKE_CURL_FAIL_TIMES", "0"))
if os.environ.get("FAKE_CURL_FAIL") == "1" or count <= fail_times:
    sys.exit(7)
print("OK")
'''


class MaintenanceCtlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.base = Path(self.tempdir.name)
        self.state = self.base / "state"
        self.state.mkdir()
        self.bin = self.base / "bin"
        self.bin.mkdir()
        self.command_log = self.base / "commands.log"
        self.maintenance_log = self.base / "maintenance.log"
        self._write_executable("systemctl", FAKE_SYSTEMCTL)
        self._write_executable("ss", FAKE_SS)
        self._write_executable("nvidia-smi", FAKE_NVIDIA_SMI)
        self._write_executable("curl", FAKE_CURL)
        self.set_state()
        self.env = os.environ.copy()
        self.env.update(
            {
                "PATH": f"{self.bin}:/usr/bin:/bin",
                "FAKE_STATE_DIR": str(self.state),
                "FAKE_COMMAND_LOG": str(self.command_log),
                "L3MS_MAINTENANCE_LOG": str(self.maintenance_log),
                "L3MS_MAINTENANCE_HEALTH_TIMEOUT": "2",
                "L3MS_ROUTER_URL": "http://router.test:8080",
            }
        )
        for key in (
            "FAKE_FAIL_ACTION",
            "FAKE_CURL_FAIL",
            "FAKE_CURL_FAIL_TIMES",
            "FAKE_GPU_FAIL",
            "FAKE_GPU_OUTPUT",
            "FAKE_KEEP_LISTENERS",
            "FAKE_SS_FAIL",
            "L3MS_ROUTER_UNIT",
            "L3MS_UI_PORT",
            "L3MS_TAILSCALE_HOST",
            "L3MS_MAINTENANCE_GPU_IGNORE",
            "L3MS_MAINTENANCE_SKIP_GPU_CHECK",
        ):
            self.env.pop(key, None)

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def _write_executable(self, name: str, content: str) -> None:
        path = self.bin / name
        path.write_text(textwrap.dedent(content), encoding="utf-8")
        path.chmod(0o755)

    def set_state(
        self,
        *,
        active: str = "active",
        enabled: str = "enabled",
        killmode: str = "control-group",
        listeners: str = "",
    ) -> None:
        (self.state / "active").write_text(active, encoding="utf-8")
        (self.state / "enabled").write_text(enabled, encoding="utf-8")
        (self.state / "killmode").write_text(killmode, encoding="utf-8")
        (self.state / "listeners").write_text(listeners, encoding="utf-8")

    def run_ctl(self, *args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
            env=env or self.env,
            check=False,
        )

    def commands(self) -> str:
        return self.command_log.read_text(encoding="utf-8") if self.command_log.exists() else ""

    def assert_no_lifecycle(self, *actions: str) -> None:
        commands = self.commands()
        for action in actions:
            self.assertNotIn(f"--user {action} ", commands)

    def test_status_reports_state_and_redacts_environment(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        self.maintenance_log.write_text("2026-12-19T00:00:00Z action=on reason=test\n", encoding="utf-8")
        result = self.run_ctl("maintenance", "status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("active: inactive", result.stdout)
        self.assertIn("enabled: masked", result.stdout)
        self.assertIn("KillMode: control-group", result.stdout)
        self.assertIn("L3MS_ROOT: /fake/l3ms", result.stdout)
        self.assertIn("action=on reason=test", result.stdout)
        self.assertNotIn("fake-secret", result.stdout + result.stderr)

    def test_on_dry_run_prints_plan_without_changes_or_log(self) -> None:
        result = self.run_ctl("maintenance", "on", "--dry-run", "--reason", "engine upgrade")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[dry-run] systemctl --user stop llama-swap.service", result.stdout)
        self.assertIn("[dry-run] systemctl --user mask llama-swap.service", result.stdout)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "active")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "enabled")
        self.assertFalse(self.maintenance_log.exists())
        self.assert_no_lifecycle("stop", "mask")

    def test_on_refuses_process_killmode(self) -> None:
        self.set_state(killmode="process")
        result = self.run_ctl("maintenance", "on", "--yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("KillMode=process", result.stderr)
        self.assertIn("control-group", result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "active")
        self.assert_no_lifecycle("stop", "mask")

    def test_on_requires_confirmation_without_a_tty(self) -> None:
        result = self.run_ctl("maintenance", "on")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--yes", result.stderr)
        self.assert_no_lifecycle("stop", "mask")

    def test_on_stops_masks_verifies_and_logs(self) -> None:
        self.set_state(
            listeners=(
                'LISTEN 0 5 0.0.0.0:8080 0.0.0.0:* users:(("llama-swap",pid=1,fd=3))\n'
                'LISTEN 0 5 [::]:8089 [::]:* users:(("strata",pid=2,fd=4))\n'
            )
        )
        result = self.run_ctl("maintenance", "on", "--yes", "--reason", "engine upgrade")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "inactive")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        commands = self.commands()
        self.assertLess(commands.index("--user stop "), commands.index("--user mask "))
        log = self.maintenance_log.read_text(encoding="utf-8")
        self.assertIn("action=on", log)
        self.assertIn("previous_active=active", log)
        self.assertIn("reason=engine upgrade", log)
        self.assertIn("clients are not paused", result.stdout)

    def test_on_is_idempotent_when_already_stopped_masked_and_verified(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        result = self.run_ctl("maintenance", "on", "--yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already on and verified", result.stdout)
        self.assert_no_lifecycle("stop", "mask")

    def test_on_retry_refuses_orphan_listener_and_dry_run_does_not_log(self) -> None:
        self.set_state(
            active="inactive",
            enabled="masked",
            listeners='LISTEN 0 5 [::]:8089 [::]:* users:(("strata",pid=2,fd=4))\n',
        )
        result = self.run_ctl("maintenance", "on", "--yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("shutdown verification failed", result.stderr)
        self.assertNotIn("already on and verified", result.stdout)
        self.assertIn(
            "outcome=fail stage=verify",
            self.maintenance_log.read_text(encoding="utf-8"),
        )
        log_before = self.maintenance_log.read_text(encoding="utf-8")
        dry_run = self.run_ctl("maintenance", "on", "--dry-run")
        self.assertNotEqual(dry_run.returncode, 0)
        self.assertEqual(self.maintenance_log.read_text(encoding="utf-8"), log_before)
        self.assert_no_lifecycle("stop", "mask")

    def test_on_retry_refuses_foreign_gpu_process(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_GPU_OUTPUT"] = "4242, /usr/bin/python3, 11000 MiB"
        result = self.run_ctl("maintenance", "on", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("non-desktop GPU compute processes remain", result.stderr)
        self.assertIn(
            "outcome=fail stage=gpu",
            self.maintenance_log.read_text(encoding="utf-8"),
        )
        self.assert_no_lifecycle("stop", "mask")

    def test_off_active_unmasked_still_requires_health(self) -> None:
        self.set_state(active="active", enabled="enabled")
        healthy = self.run_ctl("maintenance", "off", "--yes")
        self.assertEqual(healthy.returncode, 0, healthy.stderr)
        self.assertIn("active, unmasked, and healthy", healthy.stdout)

        env = self.env.copy()
        env["FAKE_CURL_FAIL"] = "1"
        unhealthy = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(unhealthy.returncode, 0)
        self.assertIn("health failed", unhealthy.stderr)
        self.assert_no_lifecycle("unmask", "start", "stop", "mask")

    def test_on_stop_failure_does_not_mask_or_log_success(self) -> None:
        env = self.env.copy()
        env["FAKE_FAIL_ACTION"] = "stop"
        result = self.run_ctl("maintenance", "on", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "active")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "enabled")
        self.assertIn("outcome=fail stage=stop", self.maintenance_log.read_text(encoding="utf-8"))
        self.assert_no_lifecycle("mask")

    def test_off_refuses_occupied_maintenance_port(self) -> None:
        self.set_state(
            active="inactive",
            enabled="masked",
            listeners='LISTEN 0 5 [::]:8089 [::]:* users:(("strata",pid=2,fd=4))\n',
        )
        result = self.run_ctl("maintenance", "off", "--yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ports are occupied", result.stderr)
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        self.assert_no_lifecycle("unmask", "start")

    def test_off_refuses_foreign_gpu_compute_process(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_GPU_OUTPUT"] = "4242, /usr/bin/python3 --api-key=fake-secret, 11000 MiB"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("non-desktop GPU compute processes", result.stderr)
        self.assertIn("python3", result.stderr)
        self.assertNotIn("fake-secret", result.stdout + result.stderr)
        self.assert_no_lifecycle("unmask", "start")

    def test_off_ignores_desktop_processes_and_sanitizes_gpu_arguments(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_GPU_OUTPUT"] = (
            "38632, /usr/bin/kwin_wayland, 13 MiB\n"
            "571239, /usr/lib/ardia/ardia --type=gpu-process --token=fake-secret, 12 MiB"
        )
        result = self.run_ctl("maintenance", "off", "--dry-run", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[dry-run] systemctl --user start llama-swap.service", result.stdout)
        self.assertIn("kwin_wayland", result.stdout)
        self.assertIn("ardia", result.stdout)
        self.assertNotIn("fake-secret", result.stdout + result.stderr)
        self.assertNotIn("--type=gpu-process", result.stdout + result.stderr)
        self.assert_no_lifecycle("unmask", "start")

    def test_off_dry_run_prints_plan_without_changes_or_log(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        result = self.run_ctl("maintenance", "off", "--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[dry-run] systemctl --user unmask llama-swap.service", result.stdout)
        self.assertIn("[dry-run] systemctl --user start llama-swap.service", result.stdout)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "inactive")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        self.assertFalse(self.maintenance_log.exists())
        self.assert_no_lifecycle("unmask", "start")

    def test_off_unmasks_starts_checks_health_and_logs(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        result = self.run_ctl("maintenance", "off", "--yes", "--reason", "upgrade complete")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "active")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "enabled")
        commands = self.commands()
        self.assertLess(commands.index("--user unmask "), commands.index("--user reset-failed "))
        self.assertLess(commands.index("--user reset-failed "), commands.index("--user start "))
        self.assertIn("curl -fsS -m 1 http://router.test:8080/health", commands)
        log = self.maintenance_log.read_text(encoding="utf-8")
        self.assertIn("action=off", log)
        self.assertIn("reason=upgrade complete", log)
        self.assertIn("health=ok", log)
        self.assertIn("smoke <model>", result.stdout)
        self.assertIn("failed jobs are not replayed", result.stdout)

    def test_off_health_failure_rolls_back_to_stopped_and_masked(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_CURL_FAIL"] = "1"
        env["L3MS_MAINTENANCE_HEALTH_TIMEOUT"] = "1"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("health wait expired", result.stderr)
        self.assertIn("stopped and re-masked", result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "inactive")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        log = self.maintenance_log.read_text(encoding="utf-8")
        self.assertIn("outcome=fail stage=health rollback=ok", log)
        commands = self.commands()
        self.assertLess(commands.index("--user start "), commands.index("--user stop "))

    def test_off_health_retry_can_succeed(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_CURL_FAIL_TIMES"] = "1"
        env["L3MS_MAINTENANCE_HEALTH_TIMEOUT"] = "3"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "active")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "enabled")
        self.assertEqual((self.state / "curl_count").read_text(encoding="utf-8"), "2")
        self.assertIn("outcome=ok", self.maintenance_log.read_text(encoding="utf-8"))

    def test_off_start_failure_rolls_back_and_logs(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_FAIL_ACTION"] = "start"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stopped and re-masked", result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "inactive")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        self.assertIn(
            "outcome=fail stage=start rollback=ok",
            self.maintenance_log.read_text(encoding="utf-8"),
        )

    def test_off_rollback_mask_failure_warns_about_auto_start(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_FAIL_ACTION"] = "start,mask"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("auto-start", result.stderr)
        self.assertIn("CRITICAL", result.stderr)
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "enabled")
        self.assertIn(
            "outcome=fail stage=start rollback=failed",
            self.maintenance_log.read_text(encoding="utf-8"),
        )

    def test_off_unmask_failure_does_not_start(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_FAIL_ACTION"] = "unmask"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        self.assertIn(
            "outcome=fail stage=unmask",
            self.maintenance_log.read_text(encoding="utf-8"),
        )
        self.assert_no_lifecycle("start")

    def test_off_reset_failed_failure_does_not_block_start(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_FAIL_ACTION"] = "reset-failed"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "active")
        self.assertIn("reset_failed=1", self.maintenance_log.read_text(encoding="utf-8"))

    def test_off_refuses_active_but_masked_unit(self) -> None:
        self.set_state(active="active", enabled="masked")
        result = self.run_ctl("maintenance", "off", "--yes")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("active but masked", result.stderr)
        self.assert_no_lifecycle("unmask", "start", "stop")

    def test_off_refuses_ss_query_failure(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_SS_FAIL"] = "1"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("listener preflight", result.stderr)
        self.assert_no_lifecycle("unmask", "start")

    def test_off_refuses_gpu_query_failure(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["FAKE_GPU_FAIL"] = "1"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("GPU preflight", result.stderr)
        self.assert_no_lifecycle("unmask", "start")

    def test_gpu_ignore_requires_exact_basename(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["L3MS_MAINTENANCE_GPU_IGNORE"] = "python3"
        env["FAKE_GPU_OUTPUT"] = "4242, /usr/bin/my_python3_tool, 100 MiB"
        refused = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("my_python3_tool", refused.stderr)

        env["FAKE_GPU_OUTPUT"] = "4242, /usr/bin/python3, 100 MiB"
        allowed = self.run_ctl("maintenance", "off", "--dry-run", env=env)
        self.assertEqual(allowed.returncode, 0, allowed.stderr)

    def test_gpu_ignore_metacharacters_are_literal(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["L3MS_MAINTENANCE_GPU_IGNORE"] = "python."
        env["FAKE_GPU_OUTPUT"] = "4242, /usr/bin/pythonX, 100 MiB"
        result = self.run_ctl("maintenance", "off", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("pythonX", result.stderr)
        self.assert_no_lifecycle("unmask", "start")

    def test_off_honors_explicit_gpu_skip(self) -> None:
        self.set_state(active="inactive", enabled="masked")
        env = self.env.copy()
        env["L3MS_MAINTENANCE_SKIP_GPU_CHECK"] = "1"
        env["FAKE_GPU_OUTPUT"] = "4242, /usr/bin/python3, 100 MiB"
        result = self.run_ctl("maintenance", "off", "--dry-run", env=env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_no_lifecycle("unmask", "start")

    def test_on_mask_failure_logs_partial_state(self) -> None:
        env = self.env.copy()
        env["FAKE_FAIL_ACTION"] = "mask"
        result = self.run_ctl("maintenance", "on", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "inactive")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "enabled")
        self.assertIn(
            "outcome=fail stage=mask",
            self.maintenance_log.read_text(encoding="utf-8"),
        )

    def test_on_listener_verification_failure_is_not_success(self) -> None:
        self.set_state(
            listeners='LISTEN 0 5 [::]:8089 [::]:* users:(("strata",pid=2,fd=4))\n'
        )
        env = self.env.copy()
        env["FAKE_KEEP_LISTENERS"] = "1"
        result = self.run_ctl("maintenance", "on", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "inactive")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        self.assertIn(
            "outcome=fail stage=verify",
            self.maintenance_log.read_text(encoding="utf-8"),
        )
        self.assertNotIn("Maintenance on complete", result.stdout)

    def test_on_gpu_conflict_after_stop_is_not_success(self) -> None:
        env = self.env.copy()
        env["FAKE_GPU_OUTPUT"] = "4242, /usr/bin/python3, 11000 MiB"
        result = self.run_ctl("maintenance", "on", "--yes", env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("mask remains in place", result.stderr)
        self.assertEqual((self.state / "active").read_text(encoding="utf-8"), "inactive")
        self.assertEqual((self.state / "enabled").read_text(encoding="utf-8"), "masked")
        self.assertIn(
            "outcome=fail stage=gpu",
            self.maintenance_log.read_text(encoding="utf-8"),
        )
        self.assertNotIn("Maintenance on complete", result.stdout)

    def test_existing_restart_command_still_uses_router_unit(self) -> None:
        self.set_state(active="inactive")
        result = self.run_ctl("restart")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--user restart llama-swap.service", self.commands())
        self.assertIn("active", result.stdout)


if __name__ == "__main__":
    unittest.main()
