//! Finds a complete Maju release on GitHub and verifies it before replacing the app.
use crate::tr;
use anyhow::{Context, Result, bail};
use std::{
    env, ffi::CString, fs, io,
    os::unix::{ffi::OsStrExt, fs::PermissionsExt, process::CommandExt},
    path::{Path, PathBuf},
    process::{Command, Stdio},
};
use tempfile::{Builder, TempDir};

const RELEASES: &str = "https://api.github.com/repos/rapidrabbit76/maju/releases/latest";
const FILES: &str = "https://github.com/rapidrabbit76/maju/releases/download";
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

fn parts(v: &str) -> Option<[u32; 3]> {
    let mut fields = v.split('.');
    let mut result = [0; 3];
    for part in &mut result {
        let field = fields.next()?;
        *part = field.parse().ok()?;
        if part.to_string() != field {
            return None;
        }
    }
    fields.next().is_none().then_some(result)
}

pub fn newer(tag: &str, now: &str) -> bool {
    let tag = tag.strip_prefix('v').unwrap_or(tag);
    matches!((parts(tag), parts(now)), (Some(a), Some(b)) if a > b)
}

fn curl(args: &[&str]) -> Result<Vec<u8>> {
    let out = Command::new("/usr/bin/curl")
        .args(["-q", "-gfsSL", "--proto", "=https", "--connect-timeout", "10", "--retry", "2"])
        .args(args)
        .stdin(Stdio::null())
        .output()?;
    if !out.status.success() {
        bail!("{}", String::from_utf8_lossy(&out.stderr).trim());
    }
    Ok(out.stdout)
}

fn available<'a>(body: &'a serde_json::Value, now: &str) -> Option<&'a str> {
    let tag = body["tag_name"].as_str()?;
    let assets = body["assets"].as_array()?;
    if body["draft"] != false || body["prerelease"] != false || !newer(tag, now) {
        return None;
    }
    for file in ["Maju.dmg", "SHA256SUMS.txt"] {
        if !assets.iter().any(|asset| asset["name"] == file) {
            return None;
        }
    }
    tag.strip_prefix('v')
}

pub fn look() -> Result<Option<String>> {
    let url = env::var("MAJU_RELEASES").unwrap_or_else(|_| RELEASES.into());
    let body = serde_json::from_slice(&curl(&["--max-time", "20", "--url", &url])?)?;
    Ok(available(&body, VERSION).map(str::to_owned))
}

fn checksum(sums: &str) -> Option<&str> {
    let mut hashes = sums.lines().filter_map(|line| line.strip_suffix("  Maju.dmg"));
    let hash = hashes.next()?;
    (hashes.next().is_none() && hash.len() == 64 && hash.bytes().all(|b| b.is_ascii_hexdigit())).then_some(hash)
}

/// The .app this process runs from. None for a bare binary.
fn bundle() -> Option<PathBuf> {
    let exe = env::current_exe().ok()?;
    let app = exe.ancestors().nth(3)?;
    (app.extension()? == "app" && exe.ends_with("Contents/MacOS/Maju")).then(|| app.to_path_buf())
}

fn run(program: &str, args: &[&Path]) -> Result<()> {
    let out = Command::new(program).args(args).stdin(Stdio::null()).output()?;
    if !out.status.success() {
        bail!("{program}: {}", String::from_utf8_lossy(&out.stderr).trim());
    }
    Ok(())
}

fn verify_identity(app: &Path, version: &str) -> Result<()> {
    let plist = app.join("Contents/Info.plist");
    for (key, expected) in [
        ("CFBundleIdentifier", "dev.yslee.dumdum"),
        ("CFBundleExecutable", "Maju"),
        ("CFBundleShortVersionString", version),
    ] {
        let field = Command::new("/usr/bin/plutil")
            .args(["-extract", key, "raw", "-expect", "string", "-n"]).arg(&plist).output()?;
        if !field.status.success() || field.stdout != expected.as_bytes() {
            bail!("Maju.app: {key}");
        }
    }
    Ok(())
}

pub fn stage(parent: &Path) -> io::Result<TempDir> {
    Builder::new().prefix(".Maju.").permissions(fs::Permissions::from_mode(0o700)).tempdir_in(parent)
}

/// Downloads, checks and unpacks the new app next to the old one. Nothing is replaced yet.
pub fn fetch(version: &str) -> Result<TempDir> {
    if parts(version).is_none() || !newer(version, VERSION) {
        bail!("version {version}");
    }
    let app = bundle().context(tr("응용 프로그램에 설치한 앱에서만 업데이트할 수 있어요", "Only an installed app can update itself"))?;
    let staged = stage(app.parent().context("bundle")?)?;
    let new = staged.path().join("Maju.app");
    let base = env::var("MAJU_FILES").unwrap_or_else(|_| format!("{FILES}/v{version}"));
    let work = stage(&env::temp_dir())?;
    let (dmg, disk) = (work.path().join("Maju.dmg"), work.path().join("disk"));
    let sums = String::from_utf8(curl(&["--max-time", "30", "--url", &format!("{base}/SHA256SUMS.txt")])?)?;
    let wanted = checksum(&sums).context("SHA256SUMS.txt: Maju.dmg")?;
    curl(&["--max-time", "900", "--url", &format!("{base}/Maju.dmg"), "-o", dmg.to_str().context("path")?])
        .context(tr("새 버전을 받지 못했어요", "Could not download the update"))?;
    let got = Command::new("/usr/bin/shasum").args(["-a", "256", "Maju.dmg"]).current_dir(work.path()).output()?;
    if !got.status.success() || !got.stdout.eq_ignore_ascii_case(format!("{wanted}  Maju.dmg\n").as_bytes()) {
        bail!("{}", tr("받은 파일이 깨졌어요. 다시 해 주세요", "The download is damaged. Please try again"));
    }
    let mounted = Command::new("/usr/bin/hdiutil")
        .args(["attach", "-quiet", "-nobrowse", "-readonly", "-mountpoint"])
        .args([&disk, &dmg])
        .status()?;
    if !mounted.success() {
        bail!("hdiutil");
    }
    let inside = disk.join("Maju.app");
    let copied = run("/usr/bin/ditto", &[&inside, &new]);
    run("/usr/bin/hdiutil", &[Path::new("detach"), Path::new("-quiet"), &disk])?;
    copied.context(tr("새 앱을 넣을 수 없어요", "Could not put the new app in place"))?;
    let exe = new.join("Contents/MacOS/Maju");
    if new.is_symlink() || exe.is_symlink() || !exe.is_file() || exe.metadata()?.permissions().mode() & 0o111 == 0 {
        bail!("Maju.app");
    }
    verify_identity(&new, version)?;
    run("/usr/bin/codesign", &[
        Path::new("--verify"), Path::new("--deep"), Path::new("--strict"),
        Path::new("--architecture"), Path::new("arm64"), &new,
    ])?;
    Ok(staged)
}

/// macOS exchanges both directories atomically, leaving both untouched on failure.
pub fn exchange(a: &Path, b: &Path) -> io::Result<()> {
    let a = CString::new(a.as_os_str().as_bytes())?;
    let b = CString::new(b.as_os_str().as_bytes())?;
    if unsafe { libc::renamex_np(a.as_ptr(), b.as_ptr(), libc::RENAME_SWAP) } != 0 {
        return Err(io::Error::last_os_error());
    }
    Ok(())
}

pub fn swap(staged: TempDir) -> Result<()> {
    let app = bundle().context("bundle")?;
    let new = staged.path().join("Maju.app");
    verify_identity(&app, VERSION)?;
    exchange(&new, &app)?;
    let script = r#"
while kill -0 "$1" 2>/dev/null; do /bin/sleep 0.2; done
[ -n "$MAJU_NO_OPEN" ] || /usr/bin/open "$2"
"#;
    if let Err(err) = Command::new("/bin/sh")
        .args(["-c", script, "swap", &std::process::id().to_string()])
        .arg(&app)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .process_group(0)
        .spawn()
    {
        if exchange(&new, &app).is_err() {
            bail!("{err}; previous app: {}", staged.keep().display());
        }
        return Err(err.into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn versions_compare_by_number() {
        assert!(newer("v0.0.10", "0.0.9") && newer("0.1.0", "0.0.99") && newer("v1.0.0", "0.9.9"));
        for tag in ["v0.0.1", "0.0.0", "v0.0", "nightly", "v0.0.2-beta", "vv0.0.2", "0.0.+2", "0.0.02", ""] {
            assert!(!newer(tag, "0.0.1"), "{tag}");
        }
    }

    #[test]
    fn only_offer_a_complete_maju_release() {
        let mut release = serde_json::json!({"tag_name": "v1.2.3", "draft": false, "prerelease": false,
            "assets": [{"name": "Maju.dmg"}, {"name": "SHA256SUMS.txt"}]});
        assert_eq!(available(&release, "0.0.4"), Some("1.2.3"));
        assert_eq!(available(&release, "1.2.3"), None);
        for (field, value) in [("draft", true.into()), ("prerelease", true.into()), ("tag_name", "1.2.3".into())] {
            let mut other = release.clone();
            other[field] = value;
            assert_eq!(available(&other, "0.0.4"), None);
        }
        release["assets"][0]["name"] = "DumDum.dmg".into();
        assert_eq!(available(&release, "0.0.4"), None);
        release["assets"] = serde_json::json!([{"name": "Maju.dmg"}]);
        assert_eq!(available(&release, "0.0.4"), None);
    }

    #[test]
    fn checksum_must_name_the_exact_disk_image_once() {
        let hash = "a".repeat(64);
        let line = format!("{hash}  Maju.dmg");
        assert_eq!(checksum(&format!("{hash}  Maju.apk\n{line}\n")), Some(hash.as_str()));
        for bad in [format!("{hash}  DumDum.dmg"), format!("{hash}Maju.dmg"), format!("{line}\n{line}"),
            format!("{hash}  ../Maju.dmg"), format!("{}  Maju.dmg", "g".repeat(64))] {
            assert_eq!(checksum(&bad), None);
        }
    }

    #[test]
    fn bundle_must_match_the_tag_and_executable_even_with_the_legacy_id() {
        let dir = tempfile::tempdir().unwrap();
        fs::create_dir(dir.path().join("Contents")).unwrap();
        let plist = dir.path().join("Contents/Info.plist");
        let info = include_str!("../Info.plist");
        fs::write(&plist, info).unwrap();
        verify_identity(dir.path(), VERSION).unwrap();
        assert!(verify_identity(dir.path(), "0.0.3").is_err());
        fs::write(&plist, info.replace("Maju", "DumDum")).unwrap();
        assert!(verify_identity(dir.path(), VERSION).is_err());
    }

    #[test]
    fn failed_exchange_preserves_the_existing_directory() {
        let dir = tempfile::tempdir().unwrap();
        let old = dir.path().join("old");
        let new = dir.path().join("new");
        fs::create_dir(&old).unwrap();
        fs::write(old.join("original"), []).unwrap();
        assert!(exchange(&new, &old).is_err());
        assert!(old.join("original").is_file());
        fs::create_dir(&new).unwrap();
        fs::write(new.join("replacement"), []).unwrap();
        exchange(&new, &old).unwrap();
        assert!(new.join("original").is_file() && old.join("replacement").is_file());
    }
}
