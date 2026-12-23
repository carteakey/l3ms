use std::process::ExitCode;

fn main() -> ExitCode {
    l3ms::error_log::install_panic_hook();
    match l3ms::cli::run() {
        Ok(code) => ExitCode::from(code),
        Err(error) => {
            eprintln!("error: {error:#}");
            ExitCode::FAILURE
        }
    }
}
