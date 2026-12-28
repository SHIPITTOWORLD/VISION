// VISION's Windows entry point. The launch token stays in the service process.
#![windows_subsystem = "windows"]
use std::os::windows::process::CommandExt;
use std::{env, io, process::Command, ptr};

#[link(name = "kernel32")]
extern "system" {
    fn CreateMutexW(attr: *const u8, owner: i32, name: *const u16) -> isize;
    fn CreateEventW(attr: *const u8, manual: i32, state: i32, name: *const u16) -> isize;
    fn SetEvent(handle: isize) -> i32;
    fn GetLastError() -> u32;
}
#[link(name = "user32")]
extern "system" {
    fn MessageBoxW(hwnd: isize, msg: *const u16, title: *const u16, flags: u32) -> i32;
}

fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().chain(Some(0)).collect()
}

fn run() -> io::Result<()> {
    let root = env::current_exe()?.parent().unwrap().to_path_buf();
    let check = env::args().nth(1).as_deref() == Some("--check");
    if !check {
        // The OS releases both handles when the launcher exits.
        unsafe {
            let event = CreateEventW(ptr::null(), 0, 0, wide(r"Local\VisionConsoleShow").as_ptr());
            if event == 0 { return Err(io::Error::last_os_error()); }
            let name = wide(r"Local\VisionConsoleRunning");
            let mutex = CreateMutexW(ptr::null(), 0, name.as_ptr());
            if mutex == 0 { return Err(io::Error::last_os_error()); }
            if GetLastError() == 183 {
                SetEvent(event);
                return Ok(());
            }
        }
    }
    let mut child = Command::new(root.join(r"runtime\pythonw.exe"));
    child.current_dir(&root).creation_flags(0x08000000).args(["-I", "-m", "vision"]);
    if check { child.arg("--check"); }
    else { child.args(["--desktop", "--port", "0"]); }
    if !child.status()?.success() {
        return Err(io::Error::other("The VISION runtime did not start correctly."));
    }
    Ok(())
}
fn main() {
    if let Err(error) = run() {
        if env::args().nth(1).as_deref() != Some("--check") {
            let msg = wide(&format!("{}\nReinstall VISION or check your system keychain.", error));
            unsafe { MessageBoxW(0, msg.as_ptr(), wide("VISION").as_ptr(), 0x10); }
        }
        std::process::exit(1);
    }
}
