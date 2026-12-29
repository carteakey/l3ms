use std::{
    collections::HashSet,
    process::{Command, Stdio},
    sync::atomic::{AtomicBool, Ordering},
    time::{Duration, Instant},
};

#[cfg(target_os = "linux")]
use std::fs;

use anyhow::{Context, Result};

#[derive(Debug, Clone, PartialEq)]
pub struct ResourceSnapshot {
    pub process_count: usize,
    pub cpu_percent: f64,
    pub rss_kib: u64,
    pub gpu_memory_mib: Option<u64>,
    pub disk_free_mib: Option<u64>,
    pub network_rx_bytes: Option<u64>,
    pub network_tx_bytes: Option<u64>,
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct GpuTelemetry {
    pub name: String,
    pub total_vram_mib: u64,
    pub used_vram_mib: u64,
    pub free_vram_mib: u64,
    pub gpu_util_percent: u32,
    pub mem_util_percent: u32,
    pub temperature_c: u32,
    pub power_watts: f64,
    /// Enforced power limit, when reported.
    pub power_limit_watts: Option<f64>,
    /// PCIe link as (current gen, current width, max gen, max width). The
    /// link drops to Gen1 at idle under ASPM, so read it alongside load.
    pub pcie: Option<(u32, u32, u32, u32)>,
}

/// One GPU compute process from `nvidia-smi --query-compute-apps`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct GpuProcess {
    pub pid: u32,
    pub name: String,
    pub used_mib: u64,
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct SystemMemoryTelemetry {
    pub total_ram_mib: u64,
    pub available_ram_mib: u64,
    pub used_ram_mib: u64,
    pub total_swap_mib: u64,
    pub free_swap_mib: u64,
    pub used_swap_mib: u64,
    /// Anonymous + shmem RAM held by resident model servers (`llama-*`, `strata*`),
    /// which returns to `available_ram_mib` when the model unloads.
    pub model_anon_mib: u64,
    /// Uncompressed data stored in zram swap (from `/sys/block/zram*/mm_stat`).
    pub zram_data_mib: Option<u64>,
    /// Physical RAM backing zram swap (`mem_used_total` in `mm_stat`).
    pub zram_ram_mib: Option<u64>,
    /// RAM used by `/tmp` when mounted as `tmpfs`.
    pub tmpfs_used_mib: Option<u64>,
}

impl SystemMemoryTelemetry {
    /// Available RAM plus resident model anonymous memory (what becomes free
    /// once the active model server stops, matching `inference-mode.py status`).
    pub fn effective_free_mib(&self) -> u64 {
        self.available_ram_mib.saturating_add(self.model_anon_mib)
    }
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct ServerIoTelemetry {
    pub pid: u32,
    pub read_bytes: u64,
    pub read_rate_bytes_per_sec: Option<f64>,
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct SystemTelemetrySnapshot {
    pub resource_summary: String,
    pub gpu: Option<GpuTelemetry>,
    /// Top GPU compute processes; `None` on ticks where they were not polled
    /// (they refresh on a slower cadence than the rest of the snapshot).
    pub gpu_processes: Option<Vec<GpuProcess>>,
    pub memory: Option<SystemMemoryTelemetry>,
    pub server_io: Option<ServerIoTelemetry>,
    pub host: HostTelemetry,
}

/// Local machine readings the router does not report: CPU time counters,
/// the CPU frequency governor and free space on watched mounts.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct HostTimer {
    pub name: String,
    /// None when systemd cannot answer the state query.
    pub active: Option<bool>,
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct HostTelemetry {
    /// Aggregate `/proc/stat` CPU counters as (busy, total) jiffies. Usage is
    /// the delta between two readings.
    pub cpu_jiffies: Option<(u64, u64)>,
    /// `scaling_governor` of cpu0.
    pub governor: Option<String>,
    /// CPU package temperature in Celsius from `/sys/class/hwmon` (`coretemp`/`k10temp`).
    pub cpu_temp_c: Option<f64>,
    /// Sensor label for `cpu_temp_c` (e.g. `Package id 0`, `Tctl`).
    pub cpu_temp_label: Option<String>,
    /// True when systemd `display-manager` is inactive (headless inference mode).
    pub headless: Option<bool>,
    /// Who has the GPU slot of `maintenance/gpu-slot.sh`; `None` when free.
    pub slot_holder: Option<String>,
    /// Installed L3MS user timers and the system desktop-back timer.
    pub timers: Vec<HostTimer>,
    pub disks: Vec<DiskFree>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct DiskFree {
    /// The watched path, as configured (e.g. `/home`).
    pub path: String,
    pub free_bytes: u64,
    pub total_bytes: u64,
}

impl DiskFree {
    pub fn used_percent(&self) -> u64 {
        if self.total_bytes == 0 {
            return 0;
        }
        (self.total_bytes.saturating_sub(self.free_bytes) as u128 * 100 / self.total_bytes as u128)
            as u64
    }
}

/// CPU busy percentage between two `/proc/stat` readings.
pub fn cpu_percent_between(previous: (u64, u64), current: (u64, u64)) -> Option<f64> {
    let busy = current.0.checked_sub(previous.0)?;
    let total = current.1.checked_sub(previous.1)?;
    (total > 0).then(|| busy as f64 * 100.0 / total as f64)
}

/// Parse the aggregate `cpu` line of `/proc/stat` into (busy, total) jiffies.
/// Idle and iowait count as not busy.
pub fn parse_proc_stat_cpu(text: &str) -> Option<(u64, u64)> {
    let line = text.lines().find(|line| line.starts_with("cpu "))?;
    let values = line
        .split_whitespace()
        .skip(1)
        .map(|value| value.parse::<u64>().ok())
        .collect::<Option<Vec<_>>>()?;
    if values.len() < 4 {
        return None;
    }
    // user nice system idle iowait irq softirq steal (guest time is already
    // counted in user and nice).
    let total: u64 = values.iter().take(8).sum();
    let idle = values[3] + values.get(4).copied().unwrap_or(0);
    Some((total.saturating_sub(idle), total))
}

/// Read host telemetry. `watched` paths that do not exist are skipped, and
/// paths on the same filesystem are reported once.
pub fn query_host_telemetry(watched: &[String]) -> HostTelemetry {
    #[cfg(target_os = "linux")]
    {
        let cpu_jiffies = fs::read_to_string("/proc/stat")
            .ok()
            .and_then(|text| parse_proc_stat_cpu(&text));
        let governor = fs::read_to_string("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
            .ok()
            .map(|value| value.trim().to_owned())
            .filter(|value| !value.is_empty());
        let mut seen = HashSet::new();
        let mut disks = Vec::new();
        for path in watched {
            if let Some((fsid, disk)) = statvfs_free(path) {
                if seen.insert(fsid) {
                    disks.push(disk);
                }
            }
        }
        let (cpu_temp_c, cpu_temp_label) = query_cpu_temp().unzip();
        let headless = query_headless_state();
        let timers = query_host_timers();
        HostTelemetry {
            cpu_jiffies,
            governor,
            cpu_temp_c,
            cpu_temp_label,
            headless,
            slot_holder: query_slot_holder(),
            timers,
            disks,
        }
    }
    #[cfg(not(target_os = "linux"))]
    {
        let _ = watched;
        HostTelemetry::default()
    }
}

/// Who holds the GPU slot. Read from `/proc/locks`: testing the lock itself
/// would hold it for a moment and could turn a waiting job away.
#[cfg(target_os = "linux")]
fn query_slot_holder() -> Option<String> {
    use std::os::unix::fs::MetadataExt;

    let lock =
        std::env::var("L3MS_HEAVY_LOCK").unwrap_or_else(|_| "/tmp/l3ms-heavy-job.lock".into());
    let inode = fs::metadata(&lock).ok()?.ino();
    if !flock_held(&fs::read_to_string("/proc/locks").ok()?, inode) {
        return None;
    }
    // The same folder rules as `bench_slot_dir` in bench-env.sh.
    let env = |name| std::env::var(name).ok().filter(|value| !value.is_empty());
    let dir = env("L3MS_GPU_LOG_DIR")
        .or_else(|| env("L3MS_HEAVY_LOCK").map(|lock| format!("{lock}.d")))
        .or_else(|| env("XDG_STATE_HOME").map(|state| format!("{state}/l3ms")))
        .or_else(|| env("HOME").map(|home| format!("{home}/.local/state/l3ms")))?;
    let holder = fs::read_to_string(format!("{dir}/gpu-slot.holder")).unwrap_or_default();
    let who = crate::job_history::slot_holder(&holder);
    Some(if who.is_empty() { "busy".into() } else { who })
}

/// Whether `/proc/locks` lists a held flock on `inode`. Waiters have `->`.
#[cfg(target_os = "linux")]
fn flock_held(locks: &str, inode: u64) -> bool {
    let suffix = format!(":{inode}");
    locks.lines().any(|line| {
        let fields: Vec<&str> = line.split_whitespace().collect();
        fields.get(1) == Some(&"FLOCK") && fields.get(5).is_some_and(|file| file.ends_with(&suffix))
    })
}

#[cfg(target_os = "linux")]
fn statvfs_free(path: &str) -> Option<(u64, DiskFree)> {
    use std::ffi::CString;
    use std::os::unix::fs::MetadataExt;

    let device = fs::metadata(path).ok()?.dev();
    let c_path = CString::new(path).ok()?;
    let mut stat: libc::statvfs = unsafe { std::mem::zeroed() };
    // SAFETY: `c_path` is a valid NUL-terminated string and `stat` is a
    // properly sized, writable statvfs buffer.
    if unsafe { libc::statvfs(c_path.as_ptr(), &mut stat) } != 0 {
        return None;
    }
    let block = stat.f_frsize as u64;
    Some((
        device,
        DiskFree {
            path: path.to_owned(),
            free_bytes: stat.f_bavail as u64 * block,
            total_bytes: stat.f_blocks as u64 * block,
        },
    ))
}

impl ResourceSnapshot {
    pub fn render(&self, subject: &str, elapsed_seconds: Option<u64>) -> String {
        let gpu = self
            .gpu_memory_mib
            .map(|memory| format!("{memory} MiB"))
            .unwrap_or_else(|| "n/a".to_owned());
        let elapsed = elapsed_seconds.map_or_else(String::new, |seconds| {
            format!(" elapsed={:02}:{:02}", seconds / 60, seconds % 60)
        });
        let disk = self
            .disk_free_mib
            .map_or_else(|| "n/a".to_owned(), |value| format!("{value} MiB"));
        let network = match (self.network_rx_bytes, self.network_tx_bytes) {
            (Some(rx), Some(tx)) => format!("rx={rx}B tx={tx}B"),
            _ => "n/a".to_owned(),
        };
        format!(
            "Resources: {subject}={} cpu={:.1}% ram={:.1} MiB gpu={gpu} disk={disk} net={network}{elapsed}",
            self.process_count,
            self.cpu_percent,
            self.rss_kib as f64 / 1024.0,
        )
    }
}

#[derive(Debug, Clone, PartialEq)]
struct ProcessSample {
    pid: u32,
    parent_pid: u32,
    process_group: u32,
    cpu_percent: f64,
    rss_kib: u64,
    command: String,
}

pub fn snapshot_process_group(process_group: u32) -> Result<ResourceSnapshot> {
    let processes = read_process_table()?;
    let pids = processes
        .iter()
        .filter(|process| process.process_group == process_group)
        .map(|process| process.pid)
        .collect::<HashSet<_>>();
    Ok(aggregate(&processes, &pids))
}

pub fn snapshot_descendants(parent_pid: u32) -> Result<ResourceSnapshot> {
    let processes = read_process_table()?;
    let pids = descendant_pids(&processes, parent_pid);
    Ok(aggregate(&processes, &pids))
}

/// The first running process whose command is one of `names`, tried in order.
/// The model server that owns `port`: the process naming the port on its
/// command line, else a Strata build, which takes its port from a config file.
/// Embedding and triage servers run beside it on other ports and never count.
pub fn find_main_server(names: &[&str], port: u16) -> Result<Option<u32>> {
    let candidates: Vec<(u32, String)> = read_process_table()?
        .into_iter()
        .filter_map(|process| {
            let name = command_name(&process.command).to_owned();
            names
                .contains(&name.as_str())
                .then_some((process.pid, name))
        })
        .collect();
    Ok(pick_main_server(&candidates, |pid| {
        fs::read(format!("/proc/{pid}/cmdline")).is_ok_and(|raw| {
            raw.split(|byte| *byte == 0)
                .any(|arg| arg == port.to_string().as_bytes())
        })
    }))
}

fn pick_main_server(candidates: &[(u32, String)], names_port: impl Fn(u32) -> bool) -> Option<u32> {
    candidates
        .iter()
        .find(|(pid, _)| names_port(*pid))
        .or_else(|| {
            candidates
                .iter()
                .find(|(_, name)| name.starts_with("strata"))
        })
        .map(|(pid, _)| *pid)
}

pub fn find_process_named(name: &str) -> Result<Option<u32>> {
    let processes = read_process_table()?;
    Ok(processes
        .iter()
        .find(|process| command_name(&process.command) == name)
        .map(|process| process.pid))
}

fn read_process_table() -> Result<Vec<ProcessSample>> {
    let output = {
        #[cfg(test)]
        let _fixture_guard = crate::control::process::executable_fixture_guard();
        Command::new("ps")
            .args(["-axo", "pid=,ppid=,pgid=,pcpu=,rss=,comm="])
            .env("LC_ALL", "C")
            .stdin(Stdio::null())
            .stderr(Stdio::null())
            .output()
    }
    .context("run ps for resource telemetry")?;
    anyhow::ensure!(output.status.success(), "ps exited with {}", output.status);
    Ok(parse_process_table(&String::from_utf8_lossy(
        &output.stdout,
    )))
}

fn parse_process_table(output: &str) -> Vec<ProcessSample> {
    output.lines().filter_map(parse_process_row).collect()
}

fn parse_process_row(row: &str) -> Option<ProcessSample> {
    let mut fields = row.split_whitespace();
    let pid = fields.next()?.parse().ok()?;
    let parent_pid = fields.next()?.parse().ok()?;
    let process_group = fields.next()?.parse().ok()?;
    let cpu_percent = fields.next()?.parse().ok()?;
    let rss_kib = fields.next()?.parse().ok()?;
    let command = fields.collect::<Vec<_>>().join(" ");
    if command.is_empty() {
        return None;
    }
    Some(ProcessSample {
        pid,
        parent_pid,
        process_group,
        cpu_percent,
        rss_kib,
        command,
    })
}

fn descendant_pids(processes: &[ProcessSample], parent_pid: u32) -> HashSet<u32> {
    let mut descendants = HashSet::new();
    loop {
        let before = descendants.len();
        for process in processes {
            if process.parent_pid == parent_pid || descendants.contains(&process.parent_pid) {
                descendants.insert(process.pid);
            }
        }
        if descendants.len() == before {
            return descendants;
        }
    }
}

fn aggregate(processes: &[ProcessSample], pids: &HashSet<u32>) -> ResourceSnapshot {
    let cpu_percent = processes
        .iter()
        .filter(|process| pids.contains(&process.pid))
        .map(|process| process.cpu_percent)
        .sum();
    let rss_kib = processes
        .iter()
        .filter(|process| pids.contains(&process.pid))
        .map(|process| process.rss_kib)
        .sum();
    ResourceSnapshot {
        process_count: pids.len(),
        cpu_percent,
        rss_kib,
        gpu_memory_mib: gpu_memory_mib(pids),
        disk_free_mib: disk_free_mib("."),
        network_rx_bytes: network_bytes().map(|bytes| bytes.0),
        network_tx_bytes: network_bytes().map(|bytes| bytes.1),
    }
}

fn gpu_memory_mib(pids: &HashSet<u32>) -> Option<u64> {
    if pids.is_empty() {
        return None;
    }
    let output = {
        #[cfg(test)]
        let _fixture_guard = crate::control::process::executable_fixture_guard();
        let mut command = Command::new("nvidia-smi");
        command
            .args([
                "--query-compute-apps=pid,used_memory",
                "--format=csv,noheader,nounits",
            ])
            .env("LC_ALL", "C");
        run_capped(&mut command, NVIDIA_SMI_TIMEOUT, &NVIDIA_SMI_STUCK)
    }?;
    if !output.status.success() {
        return None;
    }
    Some(parse_gpu_memory(
        &String::from_utf8_lossy(&output.stdout),
        pids,
    ))
}

fn parse_gpu_memory(output: &str, pids: &HashSet<u32>) -> u64 {
    output
        .lines()
        .filter_map(|row| {
            let (pid, memory) = row.split_once(',')?;
            let pid = pid.trim().parse::<u32>().ok()?;
            let memory = memory.trim().parse::<u64>().ok()?;
            pids.contains(&pid).then_some(memory)
        })
        .sum()
}

fn command_name(command: &str) -> &str {
    command.rsplit('/').next().unwrap_or(command)
}

fn disk_free_mib(path: &str) -> Option<u64> {
    let output = {
        #[cfg(test)]
        let _fixture_guard = crate::control::process::executable_fixture_guard();
        Command::new("df")
            .args(["-k", path])
            .env("LC_ALL", "C")
            .stdin(Stdio::null())
            .stderr(Stdio::null())
            .output()
    }
    .ok()?;
    if !output.status.success() {
        return None;
    }
    String::from_utf8_lossy(&output.stdout)
        .lines()
        .skip(1)
        .find_map(|line| line.split_whitespace().nth(3)?.parse::<u64>().ok())
        .map(|kib| kib / 1024)
}

fn network_bytes() -> Option<(u64, u64)> {
    #[cfg(target_os = "linux")]
    {
        let text = fs::read_to_string("/proc/net/dev").ok()?;
        parse_proc_net_dev(&text)
    }
    #[cfg(not(target_os = "linux"))]
    {
        None
    }
}

#[cfg(target_os = "linux")]
fn parse_proc_net_dev(text: &str) -> Option<(u64, u64)> {
    let mut rx = 0_u64;
    let mut tx = 0_u64;
    let mut found = false;
    for line in text.lines().skip(2) {
        let (_, values) = line.split_once(':')?;
        let fields = values.split_whitespace().collect::<Vec<_>>();
        if fields.len() < 9 {
            continue;
        }
        let Some(line_rx) = fields[0].parse::<u64>().ok() else {
            continue;
        };
        let Some(line_tx) = fields[8].parse::<u64>().ok() else {
            continue;
        };
        rx = rx.saturating_add(line_rx);
        tx = tx.saturating_add(line_tx);
        found = true;
    }
    found.then_some((rx, tx))
}

/// Cap on one `nvidia-smi` call: a wedged driver must not stall the telemetry
/// thread, and with it every Overview reading, indefinitely.
const NVIDIA_SMI_TIMEOUT: Duration = Duration::from_secs(5);

/// Set while a timed-out `nvidia-smi` has not exited yet.
static NVIDIA_SMI_STUCK: AtomicBool = AtomicBool::new(false);

/// Run a command with a hard timeout, capturing output like `Command::output`.
/// Returns `None` when the command cannot start or exceeds `timeout`.
///
/// A process stuck in the driver ignores SIGKILL until its system call returns,
/// so a timed-out child is reaped on its own thread. Until it exits, `stuck`
/// stays set and further calls return `None` instead of piling up behind it.
fn run_capped(
    command: &mut Command,
    timeout: Duration,
    stuck: &'static AtomicBool,
) -> Option<std::process::Output> {
    if stuck.load(Ordering::Acquire) {
        return None;
    }
    let mut child = command
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .ok()?;
    let started = Instant::now();
    loop {
        if child.try_wait().ok()?.is_some() {
            return child.wait_with_output().ok();
        }
        if started.elapsed() >= timeout {
            let _ = child.kill();
            stuck.store(true, Ordering::Release);
            std::thread::spawn(move || {
                let _ = child.wait();
                stuck.store(false, Ordering::Release);
            });
            return None;
        }
        std::thread::sleep(Duration::from_millis(10));
    }
}

pub fn query_gpu_telemetry() -> Option<GpuTelemetry> {
    let output = {
        #[cfg(test)]
        let _fixture_guard = crate::control::process::executable_fixture_guard();
        let mut command = Command::new("nvidia-smi");
        command
            .args([
                "--query-gpu=gpu_name,memory.total,memory.used,memory.free,utilization.gpu,utilization.memory,temperature.gpu,power.draw,power.limit,pcie.link.gen.current,pcie.link.width.current,pcie.link.gen.max,pcie.link.width.max",
                "--format=csv,noheader,nounits",
            ])
            .env("LC_ALL", "C");
        run_capped(&mut command, NVIDIA_SMI_TIMEOUT, &NVIDIA_SMI_STUCK)
    }?;
    if !output.status.success() {
        return None;
    }
    parse_nvidia_smi_gpu_query(&String::from_utf8_lossy(&output.stdout))
}

/// GPU compute processes holding VRAM, most first. Empty when `nvidia-smi`
/// is unavailable, times out, or nothing holds the card.
pub fn query_gpu_processes() -> Vec<GpuProcess> {
    let output = {
        #[cfg(test)]
        let _fixture_guard = crate::control::process::executable_fixture_guard();
        let mut command = Command::new("nvidia-smi");
        command
            .args([
                "--query-compute-apps=pid,process_name,used_memory",
                "--format=csv,noheader,nounits",
            ])
            .env("LC_ALL", "C");
        run_capped(&mut command, NVIDIA_SMI_TIMEOUT, &NVIDIA_SMI_STUCK)
    };
    let Some(output) = output else {
        return Vec::new();
    };
    if !output.status.success() {
        return Vec::new();
    }
    parse_gpu_processes(&String::from_utf8_lossy(&output.stdout))
}

/// Parse `--query-compute-apps=pid,process_name,used_memory` CSV, sorted by
/// VRAM descending. Names can contain commas, so split on the first and last
/// comma; rows with unparseable fields (e.g. `[N/A]` memory) are skipped.
pub fn parse_gpu_processes(output: &str) -> Vec<GpuProcess> {
    let mut processes: Vec<GpuProcess> = output
        .lines()
        .filter_map(|row| {
            let row = row.trim();
            if row.is_empty() {
                return None;
            }
            let (pid, rest) = row.split_once(',')?;
            let (name, memory) = rest.rsplit_once(',')?;
            Some(GpuProcess {
                pid: pid.trim().parse().ok()?,
                name: name.trim().to_owned(),
                used_mib: memory.trim().parse().ok()?,
            })
        })
        .collect();
    processes.sort_by(|a, b| b.used_mib.cmp(&a.used_mib).then_with(|| a.pid.cmp(&b.pid)));
    processes
}

pub fn parse_nvidia_smi_gpu_query(output: &str) -> Option<GpuTelemetry> {
    for line in output.lines() {
        let fields = line.split(',').map(str::trim).collect::<Vec<_>>();
        if fields.len() < 8 {
            continue;
        }
        let name = fields[0].to_string();
        let total_vram_mib = fields[1].parse().unwrap_or(0);
        let used_vram_mib = fields[2].parse().unwrap_or(0);
        let free_vram_mib = fields[3].parse().unwrap_or(0);
        let gpu_util_percent = fields[4].parse().unwrap_or(0);
        let mem_util_percent = fields[5].parse().unwrap_or(0);
        // Newer drivers report a fractional temperature (`48.52`).
        let temperature_c = fields[6]
            .parse::<f64>()
            .map_or(0, |value| value.round().max(0.0) as u32);
        let power_watts = fields[7].parse().unwrap_or(0.0);
        let power_limit_watts = fields.get(8).and_then(|value| value.parse().ok());
        let link = |index: usize| {
            fields
                .get(index)
                .and_then(|value| value.parse::<u32>().ok())
        };
        let pcie = match (link(9), link(10), link(11), link(12)) {
            (Some(gen), Some(width), Some(max_gen), Some(max_width)) => {
                Some((gen, width, max_gen, max_width))
            }
            _ => None,
        };
        if total_vram_mib > 0 || !name.is_empty() {
            return Some(GpuTelemetry {
                name,
                total_vram_mib,
                used_vram_mib,
                free_vram_mib,
                gpu_util_percent,
                mem_util_percent,
                temperature_c,
                power_watts,
                power_limit_watts,
                pcie,
            });
        }
    }
    None
}

pub fn query_system_memory() -> Option<SystemMemoryTelemetry> {
    #[cfg(target_os = "linux")]
    {
        let text = fs::read_to_string("/proc/meminfo").ok()?;
        let mut mem = parse_proc_meminfo(&text)?;
        mem.model_anon_mib = query_model_anon_mib();
        if let Some((data_mib, ram_mib)) = query_zram_mm_stat() {
            mem.zram_data_mib = Some(data_mib);
            mem.zram_ram_mib = Some(ram_mib);
        }
        mem.tmpfs_used_mib = query_tmpfs_used_mib("/tmp");
        Some(mem)
    }
    #[cfg(not(target_os = "linux"))]
    {
        None
    }
}

/// Parse `/sys/block/zram*/mm_stat`: `(orig_data_mib, mem_used_total_mib)`.
pub fn parse_zram_mm_stat(text: &str) -> Option<(u64, u64)> {
    let mut fields = text.split_whitespace();
    let orig_bytes: u64 = fields.next()?.parse().ok()?;
    let _compr_bytes: u64 = fields.next()?.parse().ok()?;
    let mem_used_bytes: u64 = fields.next()?.parse().ok()?;
    Some((orig_bytes / (1024 * 1024), mem_used_bytes / (1024 * 1024)))
}

/// Parse `RssAnon` + `RssShmem` (in KiB) from `/proc/<pid>/status`.
pub fn parse_proc_status_anon_shmem_kib(text: &str) -> u64 {
    let mut total = 0_u64;
    for line in text.lines() {
        if let Some((key, rest)) = line.split_once(':') {
            if matches!(key.trim(), "RssAnon" | "RssShmem") {
                if let Some(kib) = rest
                    .split_whitespace()
                    .next()
                    .and_then(|v| v.parse::<u64>().ok())
                {
                    total = total.saturating_add(kib);
                }
            }
        }
    }
    total
}

/// Select the best CPU package temperature from `(driver_name, label, millidegrees_c)` rows.
pub fn select_cpu_temp(readings: &[(String, Option<String>, i64)]) -> Option<(f64, String)> {
    const PRIORITY_DRIVERS: &[&str] = &["coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"];
    for driver in PRIORITY_DRIVERS {
        let matches: Vec<&(String, Option<String>, i64)> = readings
            .iter()
            .filter(|(name, _, milli)| name == driver && *milli > 0 && *milli < 150_000)
            .collect();
        if matches.is_empty() {
            continue;
        }
        // Prefer Package / Tctl / Tdie reading over individual cores.
        if let Some((_, label, milli)) = matches.iter().find(|(_, label, _)| {
            label.as_deref().is_some_and(|l| {
                l.starts_with("Package id")
                    || l.eq_ignore_ascii_case("Tctl")
                    || l.eq_ignore_ascii_case("Tdie")
            })
        }) {
            return Some((
                *milli as f64 / 1000.0,
                label.clone().unwrap_or_else(|| (*driver).to_owned()),
            ));
        }
        if let Some((_, label, milli)) = matches.iter().max_by_key(|(_, _, milli)| *milli) {
            return Some((
                *milli as f64 / 1000.0,
                label.clone().unwrap_or_else(|| (*driver).to_owned()),
            ));
        }
    }
    None
}

#[cfg(target_os = "linux")]
fn query_cpu_temp() -> Option<(f64, String)> {
    let mut readings = Vec::new();
    let entries = fs::read_dir("/sys/class/hwmon").ok()?;
    for entry in entries.flatten() {
        let dir = entry.path();
        let Ok(name) = fs::read_to_string(dir.join("name")) else {
            continue;
        };
        let driver = name.trim().to_owned();
        let Ok(files) = fs::read_dir(&dir) else {
            continue;
        };
        for file in files.flatten() {
            let fname = file.file_name();
            let Some(fname) = fname.to_str() else {
                continue;
            };
            if !(fname.starts_with("temp") && fname.ends_with("_input")) {
                continue;
            }
            let Ok(raw) = fs::read_to_string(file.path()) else {
                continue;
            };
            let Ok(milli) = raw.trim().parse::<i64>() else {
                continue;
            };
            let label_name = fname.replace("_input", "_label");
            let label = fs::read_to_string(dir.join(label_name))
                .ok()
                .map(|s| s.trim().to_owned())
                .filter(|s| !s.is_empty());
            readings.push((driver.clone(), label, milli));
        }
    }
    select_cpu_temp(&readings)
}

#[cfg(target_os = "linux")]
fn systemctl_output(user: bool, args: &[&str]) -> Option<std::process::Output> {
    let mut command = Command::new("systemctl");
    if user {
        command.arg("--user");
    }
    let output = {
        #[cfg(test)]
        let _fixture_guard = crate::control::process::executable_fixture_guard();
        command
            .args(args)
            .env("LC_ALL", "C")
            .stdin(Stdio::null())
            .stderr(Stdio::null())
            .output()
    };
    output.ok()
}

#[cfg(target_os = "linux")]
fn query_headless_state() -> Option<bool> {
    if !std::path::Path::new("/run/systemd/system").exists() {
        return None;
    }
    let output = systemctl_output(false, &["is-active", "display-manager"])?;
    let state = String::from_utf8_lossy(&output.stdout);
    match state.trim() {
        "active" | "activating" => Some(false),
        "inactive" | "deactivating" | "failed" => Some(true),
        _ => None,
    }
}

/// Select only the timers L3MS owns or deliberately reports. `user` selects
/// l3ms-*.timer user units; system scope selects desktop-back.timer.
fn parse_timer_units(text: &str, user: bool) -> Vec<String> {
    let mut names: Vec<String> = text
        .lines()
        .filter_map(|line| line.split_whitespace().next())
        .filter(|name| name.ends_with(".timer"))
        .filter(|name| {
            if user {
                name.starts_with("l3ms-")
            } else {
                *name == "desktop-back.timer"
            }
        })
        .map(str::to_owned)
        .collect();
    names.sort();
    names.dedup();
    names
}

#[cfg(target_os = "linux")]
fn query_timer_units(user: bool) -> Vec<HostTimer> {
    if !std::path::Path::new("/run/systemd/system").exists() {
        return Vec::new();
    }
    let Some(output) = systemctl_output(
        user,
        &[
            "list-unit-files",
            "--type=timer",
            "--no-legend",
            "--no-pager",
        ],
    ) else {
        return Vec::new();
    };
    let text = String::from_utf8_lossy(&output.stdout);
    parse_timer_units(&text, user)
        .into_iter()
        .map(|name| {
            let active = systemctl_output(user, &["is-active", &name]).and_then(|output| {
                let state = String::from_utf8_lossy(&output.stdout);
                match state.trim() {
                    "active" | "activating" => Some(true),
                    "inactive" | "deactivating" | "failed" => Some(false),
                    _ => None,
                }
            });
            HostTimer { name, active }
        })
        .collect()
}

#[cfg(target_os = "linux")]
fn query_host_timers() -> Vec<HostTimer> {
    let mut timers = query_timer_units(true);
    timers.extend(query_timer_units(false));
    timers
}

#[cfg(target_os = "linux")]
fn query_model_anon_mib() -> u64 {
    let mut total_kib = 0_u64;
    let Ok(entries) = fs::read_dir("/proc") else {
        return 0;
    };
    for entry in entries.flatten() {
        let name = entry.file_name();
        let Some(pid_str) = name.to_str() else {
            continue;
        };
        if !pid_str.bytes().all(|b| b.is_ascii_digit()) {
            continue;
        }
        let dir = entry.path();
        let Ok(comm) = fs::read_to_string(dir.join("comm")) else {
            continue;
        };
        let comm = comm.trim();
        if !(comm.starts_with("strata") || comm.starts_with("llama-")) {
            continue;
        }
        if let Ok(status) = fs::read_to_string(dir.join("status")) {
            total_kib = total_kib.saturating_add(parse_proc_status_anon_shmem_kib(&status));
        }
    }
    total_kib / 1024
}

#[cfg(target_os = "linux")]
fn query_zram_mm_stat() -> Option<(u64, u64)> {
    let entries = fs::read_dir("/sys/block").ok()?;
    let mut data_mib = 0_u64;
    let mut ram_mib = 0_u64;
    let mut found = false;
    for entry in entries.flatten() {
        let name = entry.file_name();
        if !name.to_str().is_some_and(|s| s.starts_with("zram")) {
            continue;
        }
        let Ok(text) = fs::read_to_string(entry.path().join("mm_stat")) else {
            continue;
        };
        if let Some((d, r)) = parse_zram_mm_stat(&text) {
            data_mib = data_mib.saturating_add(d);
            ram_mib = ram_mib.saturating_add(r);
            found = true;
        }
    }
    found.then_some((data_mib, ram_mib))
}

#[cfg(target_os = "linux")]
fn query_tmpfs_used_mib(mount: &str) -> Option<u64> {
    let mounts = fs::read_to_string("/proc/mounts").ok()?;
    let is_tmpfs = mounts.lines().any(|line| {
        let mut parts = line.split_whitespace();
        let _src = parts.next();
        let target = parts.next();
        let fstype = parts.next();
        target == Some(mount) && fstype == Some("tmpfs")
    });
    if !is_tmpfs {
        return None;
    }
    let (_, disk) = statvfs_free(mount)?;
    Some(disk.total_bytes.saturating_sub(disk.free_bytes) / (1024 * 1024))
}

pub fn parse_proc_meminfo(text: &str) -> Option<SystemMemoryTelemetry> {
    let mut total_ram_kib = 0_u64;
    let mut avail_ram_kib = 0_u64;
    let mut total_swap_kib = 0_u64;
    let mut free_swap_kib = 0_u64;
    for line in text.lines() {
        let Some((key, val_str)) = line.split_once(':') else {
            continue;
        };
        let num = val_str
            .split_whitespace()
            .next()
            .and_then(|s| s.parse::<u64>().ok())
            .unwrap_or(0);
        match key.trim() {
            "MemTotal" => total_ram_kib = num,
            "MemAvailable" => avail_ram_kib = num,
            "SwapTotal" => total_swap_kib = num,
            "SwapFree" => free_swap_kib = num,
            _ => {}
        }
    }
    if total_ram_kib == 0 {
        return None;
    }
    let total_ram_mib = total_ram_kib / 1024;
    let available_ram_mib = avail_ram_kib / 1024;
    let used_ram_mib = total_ram_mib.saturating_sub(available_ram_mib);
    let total_swap_mib = total_swap_kib / 1024;
    let free_swap_mib = free_swap_kib / 1024;
    let used_swap_mib = total_swap_mib.saturating_sub(free_swap_mib);
    Some(SystemMemoryTelemetry {
        total_ram_mib,
        available_ram_mib,
        used_ram_mib,
        total_swap_mib,
        free_swap_mib,
        used_swap_mib,
        ..SystemMemoryTelemetry::default()
    })
}

pub fn query_server_io(
    pid: u32,
    prev_read_bytes: Option<u64>,
    elapsed_secs: Option<f64>,
) -> Option<ServerIoTelemetry> {
    #[cfg(target_os = "linux")]
    {
        let path = format!("/proc/{pid}/io");
        let text = fs::read_to_string(&path).ok()?;
        let read_bytes = parse_proc_io(&text)?;
        let read_rate_bytes_per_sec = match (prev_read_bytes, elapsed_secs) {
            (Some(prev), Some(elapsed)) if elapsed > 0.0 => {
                let delta = read_bytes.saturating_sub(prev);
                Some(delta as f64 / elapsed)
            }
            _ => None,
        };
        Some(ServerIoTelemetry {
            pid,
            read_bytes,
            read_rate_bytes_per_sec,
        })
    }
    #[cfg(not(target_os = "linux"))]
    {
        let _ = (pid, prev_read_bytes, elapsed_secs);
        None
    }
}

pub fn parse_proc_io(text: &str) -> Option<u64> {
    for line in text.lines() {
        if let Some((key, val)) = line.split_once(':') {
            if key.trim() == "read_bytes" {
                return val.trim().parse::<u64>().ok();
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    #[test]
    fn main_server_is_never_the_embedding_server() {
        let embed = (1, "llama-server".to_owned());
        let strata = (2, "strata".to_owned());
        let chat = (3, "llama-server".to_owned());
        assert_eq!(
            pick_main_server(&[embed.clone(), strata], |_| false),
            Some(2)
        );
        assert_eq!(
            pick_main_server(&[embed.clone(), chat], |pid| pid == 3),
            Some(3)
        );
        assert_eq!(pick_main_server(&[embed], |_| false), None);
    }

    #[test]
    #[cfg(unix)]
    fn run_capped_times_out_and_skips_calls_while_a_child_is_stuck() {
        static STUCK: AtomicBool = AtomicBool::new(false);
        let started = Instant::now();
        let mut slow = Command::new("sleep");
        slow.arg("30");
        assert!(run_capped(&mut slow, Duration::from_millis(50), &STUCK).is_none());
        assert!(started.elapsed() < Duration::from_secs(10));
        // The reaper clears the flag once the killed child is gone.
        while STUCK.load(Ordering::Acquire) {
            assert!(started.elapsed() < Duration::from_secs(10), "never reaped");
            std::thread::sleep(Duration::from_millis(5));
        }
        let timeout = Duration::from_secs(10);
        assert!(run_capped(&mut Command::new("true"), timeout, &STUCK).is_some());
        STUCK.store(true, Ordering::Release);
        assert!(run_capped(&mut Command::new("true"), timeout, &STUCK).is_none());
    }

    #[test]
    fn parse_gpu_processes_sorts_and_skips_bad_rows() {
        let csv = "123, /opt/strata/engine, 11262\n456, Xorg, 302\n789, name, with, commas, 100\nbad row\n012, [N/A], [N/A]\n";
        let processes = super::parse_gpu_processes(csv);
        assert_eq!(processes.len(), 3);
        assert_eq!(processes[0].pid, 123);
        assert_eq!(processes[0].used_mib, 11262);
        assert_eq!(processes[1].name, "Xorg");
        assert_eq!(processes[2].name, "name, with, commas");
        assert_eq!(processes[2].used_mib, 100);
        assert!(super::parse_gpu_processes("").is_empty());
    }

    #[test]
    fn proc_stat_cpu_counts_idle_and_iowait_as_not_busy() {
        let text = "cpu  100 0 50 800 50 0 0 0 0 0\ncpu0 1 2 3 4 5 6 7 8 9 10\n";
        assert_eq!(super::parse_proc_stat_cpu(text), Some((150, 1000)));
        assert_eq!(super::parse_proc_stat_cpu("cpu0 1 2 3 4\n"), None);
        assert_eq!(
            super::cpu_percent_between((150, 1000), (250, 1200)),
            Some(50.0)
        );
        assert_eq!(super::cpu_percent_between((150, 1000), (150, 1000)), None);
    }

    #[test]
    fn host_telemetry_reports_one_disk_per_filesystem() {
        let watched = vec!["/".to_owned(), "/".to_owned(), "/does/not/exist".to_owned()];
        let host = super::query_host_telemetry(&watched);
        assert!(host.disks.len() <= 1);
        if let Some(disk) = host.disks.first() {
            assert!(disk.free_bytes <= disk.total_bytes);
            assert!(disk.used_percent() <= 100);
        }
    }

    use super::*;

    fn sample_processes() -> Vec<ProcessSample> {
        parse_process_table(
            " 100 1 100 1.5 1024 /usr/bin/llama-swap\n\
             101 100 100 12.5 4096 /opt/llama-server\n\
             102 101 100 3.0 2048 /opt/worker\n\
             200 1 200 99.0 9999 /bin/other\n\
             malformed row\n",
        )
    }

    #[test]
    fn parses_process_rows_and_skips_invalid_input() {
        let processes = sample_processes();
        assert_eq!(processes.len(), 4);
        assert_eq!(processes[0].pid, 100);
        assert_eq!(processes[1].cpu_percent, 12.5);
        assert_eq!(processes[2].command, "/opt/worker");
    }

    #[test]
    fn discovers_all_descendant_generations() {
        let descendants = descendant_pids(&sample_processes(), 100);
        assert_eq!(descendants, HashSet::from([101, 102]));
    }

    #[test]
    fn aggregates_only_selected_processes() {
        let processes = sample_processes();
        let snapshot = aggregate_without_gpu(&processes, &HashSet::from([100, 101, 102]));
        assert_eq!(snapshot.process_count, 3);
        assert!((snapshot.cpu_percent - 17.0).abs() < f64::EPSILON);
        assert_eq!(snapshot.rss_kib, 7168);
        assert_eq!(
            snapshot.render("procs", Some(65)),
            "Resources: procs=3 cpu=17.0% ram=7.0 MiB gpu=n/a disk=n/a net=n/a elapsed=01:05"
        );
    }

    #[test]
    fn sums_nvidia_rows_for_selected_pids() {
        let pids = HashSet::from([101, 102]);
        assert_eq!(
            parse_gpu_memory("101, 1000\n102, 250\n200, 999\nbad\n", &pids),
            1250
        );
    }

    #[test]
    fn matches_executable_basename() {
        assert_eq!(command_name("/opt/bin/llama-swap"), "llama-swap");
        assert_eq!(command_name("llama-swap"), "llama-swap");
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn parses_proc_network_counters() {
        let text = "Inter-| Receive | Transmit\n face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop fifo colls carrier compressed\n eth0: 100 1 0 0 0 0 0 0 200 2 0 0 0 0 0 0\n";
        assert_eq!(parse_proc_net_dev(text), Some((100, 200)));
    }

    #[test]
    fn parses_nvidia_smi_gpu_query() {
        let sample = "NVIDIA GeForce RTX 4070, 12282, 11678, 225, 42, 15, 44, 115.5\n";
        let fractional = "RTX 4070, 12282, 11315, 610, 1, 0, 48.52, 29.1, 165.00, 4, 16, 4, 16\n";
        let newer = parse_nvidia_smi_gpu_query(fractional).expect("fractional temperature");
        assert_eq!(newer.temperature_c, 49);
        assert_eq!(newer.power_limit_watts, Some(165.0));
        assert_eq!(newer.pcie, Some((4, 16, 4, 16)));
        let gpu = parse_nvidia_smi_gpu_query(sample).expect("valid gpu parse");
        assert_eq!(gpu.name, "NVIDIA GeForce RTX 4070");
        assert_eq!(gpu.total_vram_mib, 12282);
        assert_eq!(gpu.used_vram_mib, 11678);
        assert_eq!(gpu.free_vram_mib, 225);
        assert_eq!(gpu.gpu_util_percent, 42);
        assert_eq!(gpu.mem_util_percent, 15);
        assert_eq!(gpu.temperature_c, 44);
        assert!((gpu.power_watts - 115.5).abs() < f64::EPSILON);
    }

    #[test]
    fn parses_proc_meminfo() {
        let text = "MemTotal:       64629304 kB\n\
                    MemFree:          886480 kB\n\
                    MemAvailable:   55785092 kB\n\
                    SwapTotal:      20971516 kB\n\
                    SwapFree:       15728636 kB\n";
        let mem = parse_proc_meminfo(text).expect("valid meminfo parse");
        assert_eq!(mem.total_ram_mib, 63114);
        assert_eq!(mem.available_ram_mib, 54477);
        assert_eq!(mem.used_ram_mib, 8637);
        assert_eq!(mem.total_swap_mib, 20479);
        assert_eq!(mem.free_swap_mib, 15359);
        assert_eq!(mem.used_swap_mib, 5120);
    }

    #[test]
    fn parses_zram_mm_stat_and_proc_status_and_cpu_temp() {
        let zram = "6857551872 4347801337 4379353088 0 15257485312 13515
";
        assert_eq!(parse_zram_mm_stat(zram), Some((6539, 4176)));

        let status = "Name:	llama-server
RssAnon:	34000000 kB
RssFile:	20000000 kB
RssShmem:	102400 kB
";
        assert_eq!(parse_proc_status_anon_shmem_kib(status), 34_102_400);

        let readings = vec![
            ("nvme".into(), Some("Composite".into()), 47850),
            ("coretemp".into(), Some("Core 0".into()), 45000),
            ("coretemp".into(), Some("Package id 0".into()), 56000),
        ];
        assert_eq!(
            select_cpu_temp(&readings),
            Some((56.0, "Package id 0".into()))
        );
    }

    #[test]
    fn timer_inventory_separates_user_and_system_units() {
        let text = "l3ms-engine-check.timer enabled enabled\n\
                    arch-update.timer enabled enabled\n\
                    desktop-back.timer disabled enabled\n\
                    l3ms-engine-check.timer enabled enabled\n";
        assert_eq!(
            parse_timer_units(text, true),
            vec!["l3ms-engine-check.timer".to_owned()]
        );
        assert_eq!(
            parse_timer_units(text, false),
            vec!["desktop-back.timer".to_owned()]
        );
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn slot_lock_is_matched_by_inode_and_ignores_waiters() {
        let locks = "1: FLOCK  ADVISORY  WRITE 2492214 00:23:150073 0 EOF\n\
                     1: -> FLOCK  ADVISORY  WRITE 9 00:23:77 0 EOF\n\
                     2: POSIX  ADVISORY  WRITE 9 00:23:88 0 EOF\n";
        assert!(flock_held(locks, 150073));
        assert!(!flock_held(locks, 73), "not a suffix match");
        assert!(!flock_held(locks, 77) && !flock_held(locks, 88));
    }

    #[test]
    fn parses_proc_io() {
        let text = "rchar: 122905434\n\
                    wchar: 5192\n\
                    syscr: 30397\n\
                    syscw: 150\n\
                    read_bytes: 25495613440\n\
                    write_bytes: 24576\n";
        assert_eq!(parse_proc_io(text), Some(25495613440));
    }

    fn aggregate_without_gpu(processes: &[ProcessSample], pids: &HashSet<u32>) -> ResourceSnapshot {
        ResourceSnapshot {
            process_count: pids.len(),
            cpu_percent: processes
                .iter()
                .filter(|process| pids.contains(&process.pid))
                .map(|process| process.cpu_percent)
                .sum(),
            rss_kib: processes
                .iter()
                .filter(|process| pids.contains(&process.pid))
                .map(|process| process.rss_kib)
                .sum(),
            gpu_memory_mib: None,
            disk_free_mib: None,
            network_rx_bytes: None,
            network_tx_bytes: None,
        }
    }
}
