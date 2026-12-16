---
name: deploy-l3ms-kpc
description: Deploy the L3MS Rust application from a clean Git branch to the KPC test machine over SSH, using a real Git clone, the pinned Rust toolchain, the Python downloader environment, llama-swap service verification, and Tailscale endpoint reporting. Use when the user asks to deploy, redeploy, publish for testing, or smoke-test L3MS on KPC.
tags: [core, gpu]
---

# Deploy L3MS to KPC

Deploy a committed L3MS branch to `kpc-cachy` at `/mnt/lab/repos/l3ms` (also
reachable as `~/repos/l3ms`), build and verify it on the remote x86_64 machine,
and validate the existing user-level llama-swap service. Keep old remote
checkouts as recoverable snapshots; do not delete them during deployment.

## Workflow

### 1. Verify the local source

- Work from the repository root and inspect `git status --short --branch`.
- Require a clean worktree. If there are changes, stop and ask whether to commit
  or deploy a different committed ref.
- Record the current branch and full `git rev-parse HEAD`.
- Confirm `origin` points to the repository's GitHub remote.
- Push the selected branch with `git push -u origin <branch>` only as part of an
  explicitly requested deployment. Do not silently push unrelated branches.

### 2. Inspect the remote before changing it

- Verify `ssh kpc-cachy hostname` and inspect:
  - `/mnt/lab/repos` exists and is writable by the SSH user.
  - `/mnt/lab/repos/l3ms` is the service checkout path.
  - `systemctl --user cat llama-swap.service` and any drop-in override.
  - The service's configured `LLAMA_SWAP_LISTEN` port and `L3MS_ROOT`.
- Never print or report `LLAMA_SWAP_API_KEY`. Read it into a shell variable only
  when making authenticated health checks or launching the app.
- Check `tailscale ip -4` on KPC before reporting any endpoint URL.

### 3. Clone the branch on KPC

- Do not stream `git archive`, `scp` a source snapshot, or copy-paste the
  worktree as the normal deployment path.
- Do not clone directly into the live non-empty checkout. Clone the exact branch
  into an explicit temporary directory, for example:

  ```bash
  git clone --branch <branch> --single-branch \
    https://github.com/carteakey/l3ms.git \
    /mnt/lab/repos/l3ms-deploy-<short-sha>
  ```

- Verify the temporary clone's `git rev-parse HEAD` equals the local commit.
- Install or reuse the repository's Python environment in the temporary clone:

  ```bash
  python3 -m venv /mnt/lab/repos/l3ms-deploy-<short-sha>/.venv
  /mnt/lab/repos/l3ms-deploy-<short-sha>/.venv/bin/python3 -m pip install \
    -r /mnt/lab/repos/l3ms-deploy-<short-sha>/requirements-downloader.txt
  ```

- Install the pinned toolchain when KPC lacks it:

  ```bash
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
    | sh -s -- -y --profile minimal --default-toolchain 1.97.1
  . "$HOME/.cargo/env"
  rustup component add rustfmt clippy
  ```

### 4. Build and verify before swapping

- In the temporary clone, run the repository's locked gates:

  ```bash
  cargo fmt --all -- --check
  cargo clippy --all-targets --all-features --locked -- -D warnings
  LLAMA_SWAP_URL=http://192.0.2.1:81 cargo test --all-targets --all-features --locked
  cargo build --release --all-features --locked
  .venv/bin/python3 -m py_compile model_downloader/download_hf_model.py
  .venv/bin/python3 -m unittest discover -s model_downloader -p 'test_*.py'
  ```

- Use the reserved non-routable test URL for unit tests so a fast live
  llama-swap response cannot race the app's background model-refresh assertions.
  Test the real service separately during the smoke-test phase.

- Run CLI smoke checks without piping the Rust process into `head`; a closed
  stdout pipe can produce a broken-pipe panic:

  ```bash
  target/release/l3ms --version
  target/release/l3ms --quickstart
  target/release/l3ms --list bench > /tmp/l3ms-bench-list.out
  ```

### 5. Swap the live checkout safely

- Only after the temporary clone builds successfully, stop the user service if
  it is active. Move the existing live checkout to a unique, explicit backup
  such as `/mnt/lab/repos/l3ms-snapshot-<old-sha>`; never use `rm -rf`.
- Move the verified temporary clone into `/mnt/lab/repos/l3ms` so the existing
  service `WorkingDirectory` and `L3MS_ROOT` remain valid.
- Restart the service, then verify `systemctl --user is-active llama-swap.service`.
- If restart fails, preserve both directories and roll back by stopping the
  service, moving the new checkout aside, restoring the snapshot, and restarting.

### 6. Smoke-test the deployed app

- Derive the service port from its configured `LLAMA_SWAP_LISTEN`; do not assume
  8080. Use the service's API key only in a shell variable for a health check.
- Verify authenticated `GET /v1/models` returns HTTP 200.
- Run the deployed binary against the local service:

  ```bash
  LLAMA_SWAP_URL=http://127.0.0.1:<port> \
  LLAMA_SWAP_API_KEY="$key" \
  L3MS_DOWNLOADER_PYTHON="$PWD/.venv/bin/python3" \
  target/release/l3ms --list run > /tmp/l3ms-run-list.out
  ```

- Prefer `./maintenance/run-l3ms-kpc.sh` for interactive use; it performs the
  same environment setup and forwards arguments to the release binary.

- Report the deployed commit, remote path, build/test results, service status,
  configured port, and the current Tailscale URL (`http://<tailscale-ip>:<port>`).
- Mention that the TUI can be launched over SSH with `ssh -t kpc-cachy`, using
  `LLAMA_SWAP_URL=http://127.0.0.1:<port>` and the existing service credential.
