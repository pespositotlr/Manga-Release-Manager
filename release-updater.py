import subprocess
import json
import os
import sys
import re
import textwrap
import shutil
import zipfile
import time
import argparse
import shlex
import shutil
from datetime import datetime, timezone

try:
    import colorama
    colorama.init()
    USE_COLOR = True
except ImportError:
    USE_COLOR = False

COLOR_RESET = "\033[0m"
COLOR_CATBOX = "\033[94m"
COLOR_MEGA = "\033[91m"
COLOR_CUBARI = "\033[92m"
COLOR_MANGADEX = "\033[93m"
COLOR_PROMPT = "\033[1;32m"
COLOR_WORDPRESS = "\033[95m"
COLOR_MANGATARO = "\033[96m"
COLOR_MANGADOT = "\033[35m"
COLOR_COMIX = "\033[34m"
IMPORTANT_INFO = "\033[1;96m"

# --- CONFIGURATION ---
# Store your hashes/logins safely.
# These values have been moved to series_config.json under upload_credentials.

def run_cmd(cmd, cwd=None):
    """Utility to run commands and capture output."""
    try:
        # We capture stdout (the print output)
        result = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"Error running command: {cmd}\n{e.stderr}")
        return None
        
def get_cubari_url(series_name, chapter_number, config):
    """
    Constructs the Cubari URL using the data from series_config.json
    """
    if series_name in config:
        # Access the 'cubari_base' key directly from the config
        base_url = config[series_name]["cubari_base"]
        ch_str = format_chapter(chapter_number)
        return f"{base_url}{ch_str}/1/"
    return None
    
def get_series_from_title(post_title, config):
    """
    Looks for the series name in the post title based on the keys 
    in series_config.json.
    """    
    # We sort keys by length (longest first) to prevent partial matching 
    # (e.g., matching "Fantasia" when the title is "Fantasia 2")
    sorted_series = sorted(config.keys(), key=len, reverse=True)
    
    for series in sorted_series:
        if series.lower() in post_title.lower():
            return series
    return None
    
def find_target_folder(base_folder, chapter, volume):
    """
    Finds a folder matching "V{volume} Ch{chapter}" or just "Ch{chapter}".
    """
    # Pad chapter to 3 digits (e.g., 36 -> 036)
    ch_str = format_chapter(chapter)
    
    # Construct regex:
    # Optional V##, then Ch###, then anything else
    if volume:
        vol_str = str(volume).zfill(2)
        pattern = re.compile(rf"V{vol_str} Ch{ch_str}.*", re.IGNORECASE)
    else:
        pattern = re.compile(rf".*Ch{ch_str}.*", re.IGNORECASE)
        
    for name in os.listdir(base_folder):
        if pattern.match(name) and os.path.isdir(os.path.join(base_folder, name)):
            return name
    return None
    
def get_folder_index(base_folder, target_folder_name):
    """
    Lists directories in base_folder, sorts them alphabetically, 
    and returns the 1-based index of the target folder.
    """
    # 1. Get all items in the directory
    all_items = os.listdir(base_folder)
    
    # 2. Filter for directories only (ignore files)
    dirs = [d for d in all_items if os.path.isdir(os.path.join(base_folder, d))]
    
    # 3. Sort alphabetically, ignoring case (the same order Kaguya lists them in;
    #    a case-sensitive sort picked the wrong chapter)
    dirs.sort(key=lambda d: d.lower())
    
    # 4. Find the target index (1-based)
    if target_folder_name in dirs:
        return dirs.index(target_folder_name) + 1
    else:
        return None
        
def run_cmd_silent(cmd, cwd=None):
    """Utility to run commands and ignore all output/errors."""
    try:
        # stdout=subprocess.DEVNULL and stderr=subprocess.DEVNULL discard all output
        subprocess.run(cmd, cwd=cwd, shell=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        return True
    except subprocess.CalledProcessError:
        # We still return False so you know if it actually crashed
        return False

def color_text(text, color):
    if not USE_COLOR:
        return text
    return f"{color}{text}{COLOR_RESET}"

def format_chapter(chapter_str):
    """Pads chapter number for folder/URL matching. Handles decimals like 36.5 → 036.5"""
    parts = str(chapter_str).split(".")
    parts[0] = parts[0].zfill(3)
    return ".".join(parts)    

def wait_until_scheduled(scheduled_time_str):
    """
    Waits until the scheduled time, displaying a countdown with progress bar.
    scheduled_time_str format: "2026-05-19 11:00:00"
    """
    try:
        scheduled = datetime.strptime(scheduled_time_str, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        print(color_text(f"Error: Invalid schedule format. Use 'YYYY-MM-DD HH:MM:SS'", IMPORTANT_INFO))
        sys.exit(1)
    
    now = datetime.now()
    if scheduled <= now:
        print(color_text(f"Scheduled time {scheduled_time_str} is in the past.", IMPORTANT_INFO))
        return
    
    print(color_text("Waiting for scheduled time before proceeding with uploads.", COLOR_PROMPT))
    
    start_time = datetime.now()
    total_delta = scheduled - start_time
    total_seconds = total_delta.total_seconds()
    
    while True:
        now = datetime.now()
        if now >= scheduled:
            print(color_text("\n✅ Scheduled time reached! Starting uploads...", COLOR_PROMPT))
            break
        
        delta = scheduled - now
        days = delta.days
        hours, remainder = divmod(delta.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        
        countdown = f"Time remaining: {days}d {hours:02d}h {minutes:02d}m {seconds:02d}s"
        
        # Calculate progress percentage
        elapsed = (now - start_time).total_seconds()
        percent = int((elapsed / total_seconds) * 100)
        percent = min(percent, 100)  # Cap at 100%
        
        # Create progress bar (20 characters wide)
        bar_width = 20
        filled = int((percent / 100) * bar_width)
        empty = bar_width - filled
        progress_bar = f"[{'█' * filled}{'░' * empty}] {percent}%"
        
        # Display on a single line, overwrite with \r
        output = f"{countdown}  {progress_bar}"
        print(color_text(output, COLOR_PROMPT), end="\r", flush=True)
        
        time.sleep(1)


def boxed_url(label, url, color):
    if not url:
        return color_text(f"[ ] {label}: <no URL returned>", color)
    clean_url = url.strip()
    content = f" {clean_url} "
    width = len(content)
    border = "+" + "=" * width + "+"
    label_text = f"✅ {label}"
    label_line = label_text.center(width + 2)
    return "\n".join([
        color_text(border, color),
        color_text(label_line, color),
        color_text(f"|{content}|", color),
        color_text(border, color)
    ])


def boxed_section(title, lines, color):
    if isinstance(lines, str):
        lines = lines.splitlines()
    title_text = f"-------- {title} --------"
    width = max(len(title_text), *(len(line) for line in lines))
    border = "+" + "-" * (width + 2) + "+"
    output = [color_text(border, color)]
    output.append(color_text(f"| {title_text.ljust(width)} |", color))
    output.append(color_text(border, color))
    for line in lines:
        output.append(color_text(f"| {line.ljust(width)} |", color))
    output.append(color_text(border, color))
    return "\n".join(output)


def run_cmd_capture(cmd, cwd=None, input_data=None, env=None, shell=True, color=None, timeout=30):
    """Run a command and capture stdout/stderr for debug output."""
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            input=input_data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            shell=shell,
            env=env,
            encoding='utf-8',
            timeout=timeout
        )
        if color and result.stdout.strip():
            print(color_text(result.stdout.strip(), color))
        return result
    except subprocess.TimeoutExpired:
        print(color_text(f"⚠️ Command timed out after {timeout}s: {cmd}", IMPORTANT_INFO))
        return subprocess.CompletedProcess(args=cmd, returncode=1, stdout="", stderr="timeout")

def run_cmd_stream(cmd, cwd=None, input_data=None, env=None, shell=True, color=None, timeout=300):
    """Run a command and stream stdout/stderr in real time."""
    process = subprocess.Popen(
        cmd,
        cwd=cwd,
        stdin=subprocess.PIPE if input_data is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        shell=shell,
        env=env,
        encoding='utf-8'
    )
    output_lines = []
    if input_data is not None and process.stdin:
        process.stdin.write(input_data)
        process.stdin.close()
    if process.stdout:
        for line in process.stdout:
            line = line.rstrip("\n")
            if color:
                print(color_text(line, color), flush=True)
            else:
                print(line, flush=True)
            output_lines.append(line)
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        print(color_text(f"⚠️ Command timed out after {timeout}s: {cmd}", color or ""))
    result = subprocess.CompletedProcess(
        args=cmd,
        returncode=process.returncode,
        stdout="\n".join(output_lines),
        stderr=""
    )
    return result
        
def save_release_links(links_dict):
    with open("release_links.txt", "w") as f:
        for platform, url in links_dict.items():
            f.write(f"{platform.upper()}={url}\n")
            
def extract_url(raw: str) -> str:
    match = re.search(r'https?://\S+', raw)
    return match.group(0).strip() if match else raw.strip()
    
def normalize_url(raw: str) -> str:
    url = extract_url(raw or "")
    if url.startswith("http://") or url.startswith("https://"):
        return url
    return ""
    
def extract_title(folder_name):
    # Pattern explanation:
    # (V\d+\s+)?      -> Optional: 'V' followed by digits and space
    # (Ch|CH)\d+\s+   -> Mandatory: 'Ch' or 'CH' followed by digits and space
    # (.*)            -> Capture group: the actual title
    pattern = r"(?:V\d+\s+)?(?:Ch|CH)\d+\s+(.*)"
    
    match = re.search(pattern, folder_name)
    if match:
        return match.group(1).strip()
    return None # Return None if no pattern matches

def parse_post_time(when_str):
    """
    Checks a --schedule-post time ("YYYY-MM-DD HH:MM:SS", this computer's local time) and returns it in UTC
    ("YYYY-MM-DD HH:MM:SS"), or None (with a message) if it is malformed or not in the future.
    """
    try:
        local = datetime.strptime(when_str, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        print(color_text("Invalid --schedule-post format. Use 'YYYY-MM-DD HH:MM:SS'", IMPORTANT_INFO))
        return None
    if local <= datetime.now():
        print(color_text(f"--schedule-post time {when_str} is in the past.", IMPORTANT_INFO))
        return None
    return local.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

CHAPTER_LINK_RE = re.compile(r'<a href="[^"]*">Chapter\s*(\d+(?:\.\d+)?)</a>')


def downloads_page_with_chapter(content, chapter, url):
    """Return (new_content, action) for a Downloads page with a "Chapter N" link list.
    action: "replaced" (the chapter's link already existed), "added" (a new line after the highest
    earlier chapter, e.g. under "Uncollected Magazine Chapters:"), "unchanged" (already this url),
    or "no-list" (no earlier "Chapter N" link to add after; such pages are left alone)."""
    try:
        num = float(str(chapter).strip())
    except ValueError:
        return content, "no-list"
    label = format(num, "g")  # "042" -> "42", "10.5" stays
    new_link = f'<a href="{url}">Chapter {label}</a>'
    matches = list(CHAPTER_LINK_RE.finditer(content))
    same = [m for m in matches if float(m.group(1)) == num]
    if same:
        out = content
        for m in reversed(same):
            out = out[:m.start()] + new_link + out[m.end():]
        return out, ("unchanged" if out == content else "replaced")
    earlier = [m for m in matches if float(m.group(1)) < num]
    if not earlier:
        return content, "no-list"
    top = max(float(m.group(1)) for m in earlier)
    after = [m for m in earlier if float(m.group(1)) == top][-1]
    return content[:after.end()] + "\n" + new_link + content[after.end():], "added"


def update_downloads_page(ssh_cfg, page_slug, chapter, mega_url):
    """Put this chapter's Mega link on the series' Downloads page: swap the link if the chapter is
    listed, otherwise add a new "Chapter N" line after the highest earlier chapter. The old page is
    backed up in downloads_backups/ first, and the result is read back to check it."""
    ssh = ["ssh", "-o", "BatchMode=yes", "-i", ssh_cfg["key_path"], f"{ssh_cfg['user']}@{ssh_cfg['host']}"]

    def wp(cmd, data=None):
        r = subprocess.run(ssh + [f"cd public_html; {cmd}"], input=data, capture_output=True,
                           text=True, encoding="utf-8")
        if r.returncode != 0:
            raise RuntimeError(r.stderr.strip() or f"exit {r.returncode}")
        return r.stdout

    page_id = wp(f"wp post list --post_type=page --name={shlex.quote(page_slug)} --format=ids").strip()
    if not page_id:
        return f"❌WordPress RELEASE PAGE update skipped: page slug '{page_slug}' not found."
    content = wp(f"wp post get {page_id} --field=content")
    content = content[:-1] if content.endswith("\n") else content
    new, action = downloads_page_with_chapter(content, chapter, mega_url)
    if action == "no-list":
        return f"ℹ️WordPress RELEASE PAGE: no chapter list on '{page_slug}' to add Chapter {chapter} to; left alone (add it by hand if it belongs there)."
    if action == "unchanged":
        return f"✅WordPress RELEASE PAGE already has this Chapter {chapter} link."
    os.makedirs("downloads_backups", exist_ok=True)
    backup = os.path.join("downloads_backups", f"{page_slug}-{datetime.now():%Y%m%d-%H%M%S}.html")
    with open(backup, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    wp(f"wp post update {page_id} -", data=new)
    if f'<a href="{mega_url}">Chapter' not in wp(f"wp post get {page_id} --field=content"):
        return f"❌WordPress RELEASE PAGE update did not stick (Chapter {chapter}); backup in {backup}."
    return f"✅WordPress RELEASE PAGE update completed: Chapter {chapter} {action} (backup {backup})."


def publish_post(ssh_cfg, post_title, schedule_gmt=None):
    """
    Publishes the WordPress post with this exact title, or with schedule_gmt (UTC "YYYY-MM-DD HH:MM:SS")
    schedules it the way the WordPress editor does, so WordPress itself publishes it at that time.
    Only a draft or pending post is changed. A post that is already scheduled (status "future") is left alone,
    so it still goes out at its own time, and an already published post is not touched.
    Returns True if the post ends up published (or scheduled, when scheduling).
    """
    print(color_text("Scheduling WordPress post..." if schedule_gmt else "Publishing WordPress post...", COLOR_WORDPRESS))
    if schedule_gmt:
        # Same as Publish > Schedule in the editor: status "future" with the date set (edit_date stops
        # WordPress from replacing a draft's date with "now").
        change = f"""
          WHEN_GMT={shlex.quote(schedule_gmt)}
          NOW_GMT=$(wp eval 'echo current_time("mysql", true);')
          if [[ "$WHEN_GMT" < "$NOW_GMT" ]]; then
            echo "PUBLISH_PAST $POST_ID"
            exit 0
          fi
          WHEN_LOCAL=$(wp eval "echo get_date_from_gmt('$WHEN_GMT');")
          wp post update $POST_ID --post_status=future --post_date="$WHEN_LOCAL" --post_date_gmt="$WHEN_GMT" --edit_date=1 >/dev/null
          echo "PUBLISH_DONE $POST_ID $(wp post get $POST_ID --field=post_status) $(wp post get $POST_ID --field=post_date) (site time)"
        """
    else:
        change = """
          NOW=$(wp eval 'echo current_time("mysql");')
          wp post update $POST_ID --post_status=publish --post_date="$NOW" >/dev/null
          echo "PUBLISH_DONE $POST_ID $(wp post get $POST_ID --field=post_status) $(wp post get $POST_ID --field=url)"
        """
    remote_script = f"""
      cd public_html
      POST_TITLE={shlex.quote(post_title)}
      POST_IDS=$(wp post list --post_type=post --post_status=any --title="$POST_TITLE" --format=ids)
      set -- $POST_IDS
      if [ "$#" -eq 0 ]; then
        echo "PUBLISH_NOT_FOUND"
        exit 0
      fi
      if [ "$#" -gt 1 ]; then
        echo "PUBLISH_MULTIPLE $POST_IDS"
        exit 0
      fi
      POST_ID=$1
      STATUS=$(wp post get $POST_ID --field=post_status)
      case "$STATUS" in
        draft|pending)
          {change}
          ;;
        future)
          echo "PUBLISH_SCHEDULED $POST_ID $(wp post get $POST_ID --field=post_date)"
          ;;
        publish)
          echo "PUBLISH_ALREADY $POST_ID"
          ;;
        *)
          echo "PUBLISH_OTHER_STATUS $POST_ID $STATUS"
          ;;
      esac
    """
    clean_script = remote_script.replace('\r', '')
    ssh_cmd = [
        "ssh",
        "-i", ssh_cfg["key_path"],
        f"{ssh_cfg['user']}@{ssh_cfg['host']}",
        "/bin/bash -s"
    ]
    result = subprocess.run(ssh_cmd, input=clean_script.encode('utf-8'), capture_output=True, text=False)
    stdout = result.stdout.decode('utf-8', errors='replace') if result.stdout else ""
    stderr = result.stderr.decode('utf-8', errors='replace') if result.stderr else ""
    line = next((l for l in stdout.splitlines() if l.startswith("PUBLISH_")), "")
    parts = line.split()

    if result.returncode != 0 or not line:
        print(color_text("❌WordPress publish failed!", COLOR_WORDPRESS))
        print(color_text(stderr.strip(), COLOR_WORDPRESS))
        return False
    wanted = "future" if schedule_gmt else "publish"
    if parts[0] == "PUBLISH_DONE" and len(parts) > 2 and parts[2] == wanted:
        if schedule_gmt:
            print(color_text(f"✅WordPress post scheduled (ID {parts[1]}) for {' '.join(parts[3:])}", COLOR_WORDPRESS))
        else:
            print(color_text(f"✅WordPress post published (ID {parts[1]}): {' '.join(parts[3:])}", COLOR_WORDPRESS))
        return True
    if parts[0] == "PUBLISH_DONE":
        print(color_text(f"⚠️WordPress post {parts[1]} was updated, but its status is now '{parts[2] if len(parts) > 2 else '?'}', not '{wanted}'.", COLOR_WORDPRESS))
        return False
    if parts[0] == "PUBLISH_PAST":
        print(color_text(f"❌WordPress post {parts[1]}: the schedule time is already past on the server; not changing it.", COLOR_WORDPRESS))
        return False
    if parts[0] == "PUBLISH_SCHEDULED":
        print(color_text(f"WordPress post {parts[1]} is scheduled for {' '.join(parts[2:])}; leaving it scheduled (not publishing now).", COLOR_WORDPRESS))
        return False
    if parts[0] == "PUBLISH_ALREADY":
        print(color_text(f"WordPress post {parts[1]} is already published; nothing to do.", COLOR_WORDPRESS))
        return True
    if parts[0] == "PUBLISH_NOT_FOUND":
        print(color_text(f"❌WordPress publish: no post titled '{post_title}'.", COLOR_WORDPRESS))
    elif parts[0] == "PUBLISH_MULTIPLE":
        print(color_text(f"❌WordPress publish: more than one post titled '{post_title}' (IDs {' '.join(parts[1:])}); not publishing any.", COLOR_WORDPRESS))
    else:
        print(color_text(f"❌WordPress publish: post {parts[1]} has status '{' '.join(parts[2:])}'; not publishing.", COLOR_WORDPRESS))
    return False

def main():
    # Parse command-line arguments
    parser = argparse.ArgumentParser(description="Release updater with optional scheduled uploads")
    parser.add_argument("--schedule", type=str, help="Schedule uploads for a specific time (format: YYYY-MM-DD HH:MM:SS)")
    parser.add_argument(
        "--skip",
        nargs="+",
        type=str.lower,
        choices=["catbox", "mega", "cubari", "mangadex", "mangadot", "mangataro", "comix", "wordpress"],
        help="Upload targets to skip"
    )
    parser.add_argument("--post-title", type=str, help="WordPress Post Title")
    parser.add_argument("--file", type=str, help="Full Path to Zip")
    parser.add_argument("--chapter", type=str, help="Chapter Number")
    parser.add_argument("--volume", type=str, default="", help="Volume Number (optional)")
    parser.add_argument("--chapter-name", type=str, default="", help="Chapter Name")
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Publish the WordPress post (drafts/pending only; a scheduled post is left alone). "
             "With --file: after the uploads and link update. Without --file: publish only, no uploads."
    )
    parser.add_argument(
        "--schedule-post",
        type=str,
        help="Schedule the WordPress post to go live at this time, like Publish > Schedule in the editor "
             "(format: YYYY-MM-DD HH:MM:SS, this computer's local time; drafts/pending only). "
             "With --file: after the uploads and link update. Without --file: WordPress only, no uploads."
    )
    args = parser.parse_args()
    skip_targets = set(args.skip or [])

    schedule_gmt = None
    if args.publish and args.schedule_post:
        print(color_text("Use either --publish or --schedule-post, not both.", IMPORTANT_INFO))
        sys.exit(1)
    if args.schedule_post:
        schedule_gmt = parse_post_time(args.schedule_post)
        if not schedule_gmt:
            sys.exit(1)
    post_action = args.publish or bool(schedule_gmt)

    # Post-only mode: --publish / --schedule-post with a post title and no zip (nothing is uploaded)
    if post_action and not args.file:
        if not args.post_title:
            print(color_text("--publish / --schedule-post without --file needs --post-title.", IMPORTANT_INFO))
            sys.exit(1)
        with open('series_config.json', 'r') as f:
            config = json.load(f)
        if args.schedule:
            wait_until_scheduled(args.schedule)
        sys.exit(0 if publish_post(config["ssh_settings"], args.post_title, schedule_gmt) else 1)
    if post_action and "wordpress" in skip_targets:
        print(color_text("--publish / --schedule-post can't be used with --skip wordpress (the post would go out without this line's links).", IMPORTANT_INFO))
        sys.exit(1)

    # 1. Inputs
    post_title = args.post_title if args.post_title else input(color_text("Enter WordPress Post Title: ", COLOR_PROMPT)).strip()
    file_path = args.file if args.file else input(color_text("Enter Full Path to Zip: ", COLOR_PROMPT)).strip()
    chapter = args.chapter if args.chapter else input(color_text("Enter Chapter Number: ", COLOR_PROMPT)).strip()
    volume = args.volume if args.volume else input(color_text("Enter Volume Number (optional): ", COLOR_PROMPT)).strip()
    chapter_name = args.chapter_name if args.chapter_name else input(color_text("Enter Chapter Name (leave blank to auto-fetch): ", COLOR_PROMPT)).strip()

    # A full-volume zip never goes to Comix (it would replace the chapter there with the whole volume).
    # Volume zip = a Mega line that skips every chapter reader, or a zip named "..._Volume_...".
    readers = {"cubari", "mangadex", "mangadot", "mangataro"}
    is_volume_zip = (readers <= skip_targets and "mega" not in skip_targets) or re.search(r"volume", os.path.basename(file_path), re.I)
    if is_volume_zip and "comix" not in skip_targets:
        print(color_text("Full-volume zip: skipping Comix.", IMPORTANT_INFO))
        skip_targets.add("comix")

    # 2. Setup Configuration
    with open('series_config.json', 'r') as f:
        config = json.load(f)
        
    ssh_cfg = config["ssh_settings"]
    uploader_locations = config["uploader_locations"]
    upload_creds = config.get("upload_credentials", {})
    CATBOX_USERHASH = upload_creds.get("catbox_userhash")
    MEGA_LOGIN = upload_creds.get("mega_login")
    MEGA_PASS = upload_creds.get("mega_pass")
    if not CATBOX_USERHASH or not MEGA_LOGIN or not MEGA_PASS:
        print(color_text("Missing upload_credentials in series_config.json.", IMPORTANT_INFO))
        sys.exit(1)
        
    series = get_series_from_title(post_title, config) # Detect name
    if not series:
        print(color_text("Could not detect series from title! Please check your series_config.json.", IMPORTANT_INFO))
        sys.exit(1)
        
    series_data = config[series]
    base_path = series_data["kaguya_folder"]
    toml_file = series_data["toml"]
    downloads_page = series_data.get("downloads_page", "")
    
    print(color_text(f"Detected series: {series}", IMPORTANT_INFO))
    
    # 3. Find folder dynamically
    target_folder = find_target_folder(base_path, chapter, volume)
    if not target_folder:
    # Build folder name from available info
        ch_str = format_chapter(chapter)
        parts = []
        if volume:
            vol_str = str(volume).zfill(2)
            parts.append(f"V{vol_str}")
        parts.append(f"Ch{ch_str}")
        if chapter_name:
            parts.append(chapter_name)
        target_folder = " ".join(parts)
        target_folder_path = os.path.join(base_path, target_folder)
        print(color_text(f"Folder not found. Creating: {target_folder}", IMPORTANT_INFO))
        os.makedirs(target_folder_path, exist_ok=True)
    print(color_text(f"Found folder: {target_folder}", IMPORTANT_INFO))
    
    target_path = os.path.join(base_path, target_folder)
    print(color_text(f"Cleaning and updating folder: {target_path}", IMPORTANT_INFO))
    
    if not chapter_name:
        chapter_name = extract_title(target_folder) or ""
        if chapter_name:
            print(color_text(f"Extracted chapter title: {chapter_name}", IMPORTANT_INFO))
        else:
            print(color_text("Chapter title could not be extracted.", IMPORTANT_INFO))
        
    # Only Cubari reads the Kaguya folder (every other uploader takes the zip), so leave it alone
    # when Cubari is skipped. Otherwise a full-volume Mega line fills the chapter's folder with the whole volume.
    if "cubari" in skip_targets:
        print(color_text("Cubari skipped: Kaguya folder left unchanged.", IMPORTANT_INFO))
    else:
        # Delete existing contents
        for item in os.listdir(target_path):
            item_path = os.path.join(target_path, item)
            if os.path.isdir(item_path):
                shutil.rmtree(item_path)
            else:
                os.remove(item_path)
        print(color_text(f"Old Kaguya folder contents deleted successfully.", IMPORTANT_INFO))

        # Extract zip directly into target_path
        with zipfile.ZipFile(file_path, 'r') as zip_ref:
            # This iterates through files and extracts them to the root of target_path
            for member in zip_ref.namelist():
                # Get the filename only (stripping existing sub-folders in the zip)
                filename = os.path.basename(member)
                if filename: # Ignore directory entries in the zip
                    source = zip_ref.open(member)
                    target = open(os.path.join(target_path, filename), "wb")
                    with source, target:
                        shutil.copyfileobj(source, target)
        print(color_text(f"Kaguya folder contents updated successfully.", IMPORTANT_INFO))
    
    # 4. Get index
    folder_idx = get_folder_index(base_path, target_folder)
    print(color_text(f"Detected Kaguya folder index: {folder_idx}", IMPORTANT_INFO))
    
    # 4.5. Check for scheduled upload
    if args.schedule:
        wait_until_scheduled(args.schedule)
        
    # 5. CATBOX
    if "catbox" not in skip_targets:
        print(color_text("Uploading to Catbox...", COLOR_CATBOX))
        
        catbox_url = ""
        max_attempts = 3
        retry_delay = 5  # seconds between retries
        
        for attempt in range(1, max_attempts + 1):
            if attempt > 1:
                print(color_text(f"Retrying Catbox upload (attempt {attempt}/{max_attempts})...", COLOR_CATBOX))
                time.sleep(retry_delay)
            
            catbox_result = run_cmd_stream(
                f'catbox "{file_path}" --userhash {CATBOX_USERHASH}',
                env=os.environ.copy(),
                shell=True,
                color=COLOR_CATBOX
            )
            
            if catbox_result.returncode == 0:
                catbox_url = normalize_url(catbox_result.stdout)
                if catbox_url:
                    break  # Success
                else:
                    print(color_text("⚠️ Catbox returned exit code 0 but no valid URL.", COLOR_CATBOX))
            else:
                print(color_text(f"⚠️ Catbox upload failed (attempt {attempt}/{max_attempts}).", COLOR_CATBOX))
        
        if not catbox_url:
            print(color_text("❌ All Catbox upload attempts failed. URL will be empty.", COLOR_CATBOX))
    else:
        print(color_text("Skipping Catbox upload.", COLOR_CATBOX))
        catbox_url = ""

    print(boxed_url("Catbox", catbox_url, COLOR_CATBOX))

    # 6. MEGA
    if "mega" not in skip_targets:
        print(color_text("Uploading to Mega...", COLOR_MEGA))
        filename = os.path.basename(file_path)

        # Start the server explicitly
        print(color_text("Starting MEGAcmd server...", COLOR_MEGA))
        mega_ls_path = shutil.which("mega-ls")
        mega_server_exe = os.path.join(os.path.dirname(mega_ls_path), "MEGAcmdServer.exe")

        subprocess.Popen(
            mega_server_exe,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        # Poll until server is ready
        print(color_text("Waiting for MEGAcmd server to be ready...", COLOR_MEGA))
        for attempt in range(24):  # up to 120 seconds
            whoami = run_cmd_capture("mega-whoami", color=COLOR_MEGA, timeout=10)
            if whoami.returncode == 0 and whoami.stdout.strip():
                print(color_text(f"Server ready. Logged in as: {whoami.stdout.strip()}", COLOR_MEGA))
                break
            if "Not logged in" in whoami.stdout or "Not logged in" in whoami.stderr:
                print(color_text("Not logged in. Logging in...", COLOR_MEGA))
                run_cmd_capture(f'mega-login {MEGA_LOGIN} {MEGA_PASS}', color=COLOR_MEGA, timeout=30)
                break
            time.sleep(5)
        else:
            print(color_text("⚠️ MEGAcmd server did not become ready in time.", COLOR_MEGA))

        print(color_text("Removing old MEGA file (if exists)...", COLOR_MEGA))
        rm_result = run_cmd_capture(f'mega-rm -f "{filename}"', color=COLOR_MEGA, timeout=30)
        print(color_text(f"Mega rm stdout: {rm_result.stdout.strip()}", COLOR_MEGA))
        print(color_text(f"Mega rm stderr: {rm_result.stderr.strip()}", COLOR_MEGA))

        print(color_text("Mega put output:", COLOR_MEGA))
        put_result = run_cmd_stream(
            f'mega-put "{file_path}"',
            env=os.environ.copy(),
            shell=True,
            color=COLOR_MEGA
        )
        if put_result.returncode != 0:
            print(color_text("Warning: Mega put failed.", COLOR_MEGA))

        print(color_text("Mega export output:", COLOR_MEGA))
        mega_export = run_cmd_stream(
            f'mega-export -a "{filename}"',
            env=os.environ.copy(),
            shell=True,
            color=COLOR_MEGA
        )
        if mega_export.returncode != 0:
            print(color_text("Warning: Mega export failed.", COLOR_MEGA))
        mega_url = normalize_url(mega_export.stdout)
        
        # Clean up MEGAcmd server to free ports
        run_cmd_capture("mega-quit", timeout=15)
    else:
        print(color_text("Skipping Mega upload.", COLOR_MEGA))
        mega_url = ""
    print(boxed_url("Mega", mega_url, COLOR_MEGA))

    # 7. CUBARI
    if "cubari" not in skip_targets:
        print(color_text("Running Cubari Auto-Kaguya...", COLOR_CUBARI))
        if folder_idx:
            print(color_text(f"Detected folder index: {folder_idx}", COLOR_CUBARI))
            cmd = f'py auto_kaguya.py --base_folder "{base_path}" --number {folder_idx}'
            cubari_env = os.environ.copy()
            cubari_env['PYTHONIOENCODING'] = 'utf-8'
            cubari_env['PYTHONUTF8'] = '1'
            print(color_text("Auto-Kaguya output:", COLOR_CUBARI))
            cubari_result = run_cmd_stream(
                cmd,
                cwd=uploader_locations['auto_kaguya'],
                env=cubari_env,
                shell=True,
                color=COLOR_CUBARI
            )
            if cubari_result.returncode != 0:
                print(color_text("Warning: Kaguya tool encountered an issue.", COLOR_CUBARI))
        else:
            print(color_text("Folder not found in directory!", COLOR_CUBARI))
        cubari_url = get_cubari_url(series, chapter, config)
    else:
        print(color_text("Skipping Cubari auto-upload.", COLOR_CUBARI))
        cubari_url = ""
    print(boxed_url("Cubari", cubari_url, COLOR_CUBARI))

    # 7.5. COMIX (before MangaDex: Comix auto-copies new MangaDex chapters, and a copy blocks our own upload)
    if "comix" not in skip_targets:
        print(color_text("Uploading to Comix...", COLOR_COMIX))
        # comix_hid in series_config.json wins; otherwise the series name is looked up in Comix-Uploader's series.json
        comix_hid = series_data.get("comix_hid")
        comix_target = f'--manga {comix_hid}' if comix_hid else f'--series "{series}"'
        comix_cmd = f'py -u comix-upload.py {comix_target} --zip "{file_path}" --chapter {chapter} --title "{chapter_name}" --reupload'
        if volume:
            comix_cmd += f' --volume {volume}'
        print(color_text(comix_cmd, COLOR_COMIX))
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'

        comix_result = run_cmd_stream(
            comix_cmd,
            cwd=uploader_locations["comix_uploader"],
            env=env,
            shell=True,
            color=COLOR_COMIX,
            timeout=1800
        )

        print(color_text(f"Comix: Return Code: {comix_result.returncode}", COLOR_COMIX))

        comix_url = ""
        for line in comix_result.stdout.splitlines():
            if line.startswith("FINAL_URL:"):
                comix_url = normalize_url(line.split("FINAL_URL:")[1].strip())
                break
        if comix_url:
            print(color_text("Comix uploads wait for review; the link works once it's approved.", COLOR_COMIX))
    else:
        print(color_text("Skipping Comix upload.", COLOR_COMIX))
        comix_url = ""
    print(boxed_url("Comix", comix_url, COLOR_COMIX))

    # 8. MANGADEX
    if "mangadex" not in skip_targets:
        print(color_text("Uploading to Mangadex...", COLOR_MANGADEX))
        mangadex_cmd = f'py -u mangadex_uploader.py --series {toml_file} --zip "{file_path}" --chapter {chapter} --title "{chapter_name}" --no-partial'
        if volume:
            mangadex_cmd += f' --volume {volume}'
        print(color_text(mangadex_cmd, COLOR_MANGADEX))
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        
        result = run_cmd_stream(
            mangadex_cmd,
            cwd=uploader_locations["mangadex_uploader"],
            # --no-partial + empty stdin: if pages are still missing after retries,
            # the uploader abandons the session instead of committing a partial chapter.
            input_data="",
            env=env,
            shell=True,
            color=COLOR_MANGADEX
        )

        print(color_text(f"MangaDex: Return Code: {result.returncode}", COLOR_MANGADEX))
        if result.returncode != 0:
            print(color_text("⚠️ MangaDex upload failed; nothing partial was committed. Re-run it for MangaDex only.", IMPORTANT_INFO))

        # Extract the URL
        md_url = ""
        for line in result.stdout.splitlines():
            if line.startswith("FINAL_URL:"):
                md_url = normalize_url(line.split("FINAL_URL:")[1].strip())
                break
    else:
        print(color_text("Skipping MangaDex upload.", COLOR_MANGADEX))
        md_url = ""
    print(boxed_url("MangaDex", md_url, COLOR_MANGADEX))

    # 8.5. MANGADOT
    if "mangadot" not in skip_targets:
        mangadot_id = series_data.get("mangadot_manga_id")
        if not mangadot_id:
            print(color_text(f"Skipping Mangadot upload (no mangadot_manga_id in series_config.json for {series}).", COLOR_MANGADOT))
            mangadot_url = ""
        else:
            print(color_text("Uploading to Mangadot...", COLOR_MANGADOT))
            mangadot_cmd = f'py mangadot-upload.py --manga {mangadot_id} --zip "{file_path}" --chapter {chapter} --title "{chapter_name}" --reupload'
            if volume:
                mangadot_cmd += f' --volume {volume}'
            print(color_text(mangadot_cmd, COLOR_MANGADOT))
            env = os.environ.copy()
            env['PYTHONIOENCODING'] = 'utf-8'

            result = run_cmd_stream(
                mangadot_cmd,
                cwd=uploader_locations["mangadot_uploader"],
                env=env,
                shell=True,
                color=COLOR_MANGADOT
            )

            print(color_text(f"Mangadot: Return Code: {result.returncode}", COLOR_MANGADOT))

            mangadot_url = ""
            for line in result.stdout.splitlines():
                if line.startswith("FINAL_URL:"):
                    mangadot_url = normalize_url(line.split("FINAL_URL:")[1].strip())
                    break
    else:
        print(color_text("Skipping Mangadot upload.", COLOR_MANGADOT))
        mangadot_url = ""
    print(boxed_url("Mangadot", mangadot_url, COLOR_MANGADOT))

    # 9. MANGATARO
    if "mangataro" not in skip_targets:
        print(color_text("Uploading to Mangataro...", COLOR_MANGATARO))
        # Use f-strings to insert the dynamic series variable
        mt_cmd = f'py -u mangataro_uploader.py "{series}" {chapter} "{chapter_name}" "{file_path}"'
        mt_result = run_cmd_stream(
            mt_cmd,
            cwd=uploader_locations['mangataro_uploader'],
            env=os.environ.copy(),
            shell=True,
            color=COLOR_MANGATARO
        )

        # Detect HTML error responses (e.g. Cloudflare 524 timeout pages)
        stdout_stripped = mt_result.stdout.strip() if mt_result.stdout else ""
        if stdout_stripped.startswith("<!DOCTYPE") or stdout_stripped.startswith("<html"):
            status_match = re.search(r'Error code (\d+)', stdout_stripped)
            status_hint = f" (HTTP {status_match.group(1)})" if status_match else ""
            print(color_text(f"❌ Mangataro returned an HTML error page{status_hint} — the server timed out or is down. Skipping.", COLOR_MANGATARO))
            mt_url = ""
        elif mt_result.returncode != 0:
            print(color_text("Warning: Mangataro upload failed.", COLOR_MANGATARO))
            mt_url = ""
        elif "View here: " in stdout_stripped:
            mt_url = normalize_url(stdout_stripped.split("View here: ")[1].strip())
        else:
            mt_url = ""
    else:
        print(color_text("Skipping Mangataro upload.", COLOR_MANGATARO))
        mt_url = ""


    print(boxed_section(
        "ALL LINKS",
        [
            f"Catbox: {catbox_url}",
            f"Mega: {mega_url}",
            f"Cubari: {cubari_url}",
            f"MangaDex: {md_url}",
            f"MangaDot: {mangadot_url}",
            f"MangaTaro: {mt_url}",
            f"Comix: {comix_url}"
        ],
        COLOR_CATBOX
    ))

    # Save the links to your local file
    links = {
        "CATBOX": catbox_url,
        "MEGA": mega_url,
        "CUBARI": cubari_url,
        "MANGADEX": md_url,
        "MANGADOT": mangadot_url,
        "MANGATARO": mt_url,
        "COMIX": comix_url
    }
    save_release_links(links)
    print(color_text("Saved release links to release_links.txt", COLOR_PROMPT))
    
    if not post_title:
        print(color_text("WordPress post title is blank; skipping WordPress post/page update.", COLOR_WORDPRESS))
        return
    elif "wordpress" in skip_targets:    
        print(color_text("WordPress manually skipped, skipping WordPress post/page update.", COLOR_WORDPRESS))
        return
    
    print(color_text("Updating WordPress post...", COLOR_WORDPRESS))
    
    # You need to setup an SSH key and config for passwordless access to the server for this to work.
    # Note this updates all URLs in the post content that match the platforms. Also this applies to drafts as well as published posts.
    # 1. Prepare the remote script as a simple string
    remote_script = f"""
      cd public_html
      
      # Set variables on the remote side
      CATBOX="{catbox_url}"
      MEGA="{mega_url}"
      CUBARI="{cubari_url}"
      MANGADEX="{md_url}"
      MANGADOT="{mangadot_url}"
      MANGATARO="{mt_url}"
      COMIX="{comix_url}"

      POST_TITLE="{post_title}"
      PAGE_SLUG="{downloads_page}"
      CHAPTER="{chapter}"
      POST_ID=$(wp post list --title="$POST_TITLE" --format=ids)
      PAGE_ID=$(wp post list --post_type=page --name="$PAGE_SLUG" --format=ids)
      
      if [ -z "$POST_ID" ]; then
        echo "Error: Could not find post with title '$POST_TITLE'"
        exit 1
      fi
      
      content_cmd="wp post get $POST_ID --field=content"
      if [ -n "$CATBOX" ]; then
        content_cmd="$content_cmd | sed -E 's|https?://([^.]+\\.)*catbox\\.moe[^\\"[:space:]]*|'"$CATBOX"'|g'"
      fi
      if [ -n "$MEGA" ]; then
        content_cmd="$content_cmd | sed -E 's|https?://([^.]+\\.)?mega\\.nz[^\\"[:space:]]*|'"$MEGA"'|g'"
      fi
      if [ -n "$CUBARI" ]; then
        content_cmd="$content_cmd | sed -E 's|https?://([^.]+\\.)?cubari\\.moe[^\\"[:space:]]*|'"$CUBARI"'|g'"
      fi
      if [ -n "$MANGADEX" ]; then
        content_cmd="$content_cmd | sed -E 's|https?://([^.]+\\.)?mangadex\\.org[^\\"[:space:]]*|'"$MANGADEX"'|g'"
      fi
      if [ -n "$MANGADOT" ]; then
        content_cmd="$content_cmd | sed -E 's|https?://([^.]+\\.)?mangadot\\.net[^\\"[:space:]]*|'"$MANGADOT"'|g'"
      fi
      if [ -n "$MANGATARO" ]; then
        content_cmd="$content_cmd | sed -E 's|https?://([^.]+\\.)?mangataro\\.org[^\\"[:space:]]*|'"$MANGATARO"'|g'"
      fi
      if [ -n "$COMIX" ]; then
        # any Comix mirror (comix.to/.ws/.li/.st/...; mycomix.info lists them): they all share the same chapters
        content_cmd="$content_cmd | sed -E 's#https?://([^./]+\\.)?comix\\.[a-z]+[^\\"[:space:]]*#'"$COMIX"'#g'"
      fi
      eval "$content_cmd | wp post update $POST_ID -"
      # Posts made before Comix was added have no Comix link to replace: add one after the last "Online Reader (...)" link
      if [ -n "$COMIX" ] && ! wp post get $POST_ID --field=content | grep -qE 'https?://([^./]+\\.)?comix\\.[a-z]+'; then
        wp post get $POST_ID --field=content | awk -v url="$COMIX" '{{ lines[NR]=$0; if ($0 ~ /Online Reader \\(/ && $0 ~ /<\\/a>/) last=NR }} END {{ for (i=1; i<=NR; i++) {{ print lines[i]; if (i==last) print "<a href=\\"" url "\\">Online Reader (Comix)</a>" }} }}' | wp post update $POST_ID -
        echo "REMOTE_COMIX_LINK_ADDED"
      fi
      echo "REMOTE_POST_UPDATED"
      # The Downloads page is done afterwards in Python (update_downloads_page), which can also add a new chapter line.
    """
    
    # Strip any stray \r characters from the script string
    clean_script = remote_script.replace('\r', '')
    clean_script = clean_script.replace('\r\n', '\n').replace('\r', '\n')

    # 2. Run the command by piping the script into SSH's stdin
    ssh_cmd = [
        "ssh",
        "-i", ssh_cfg["key_path"],
        f"{ssh_cfg['user']}@{ssh_cfg['host']}",
        "/bin/bash -s"
    ]
    
    # This sends the script to the remote shell WITHOUT cramming it into a single line
    result = subprocess.run(
        ssh_cmd,
        input=clean_script.encode('utf-8'),
        capture_output=True,
        text=False
    )
    
    stdout = result.stdout.decode('utf-8', errors='replace') if result.stdout else ""
    stderr = result.stderr.decode('utf-8', errors='replace') if result.stderr else ""

    if result.returncode == 0:
        if "REMOTE_POST_UPDATED" in stdout:
            print(color_text("✅WordPress NEWS POST update completed.", COLOR_WORDPRESS))
        else:
            print(color_text("⚠️WordPress NEWS POST update completed, but no remote success marker was found.", COLOR_WORDPRESS))

        if not downloads_page:
            print(color_text("⚠️WordPress RELEASE PAGE skipped: no downloads_page in series_config.json.", COLOR_WORDPRESS))
        elif not mega_url:
            print(color_text("⚠️WordPress RELEASE PAGE skipped: Mega URL not available.", COLOR_WORDPRESS))
        else:
            try:
                print(color_text(update_downloads_page(ssh_cfg, downloads_page, chapter, mega_url), COLOR_WORDPRESS))
            except Exception as e:
                print(color_text(f"❌WordPress RELEASE PAGE update failed: {e}", COLOR_WORDPRESS))
    else:
        print(color_text("WordPress update failed!", COLOR_WORDPRESS))
        print(color_text("WordPress update stderr:", COLOR_WORDPRESS))
        print(color_text(stderr.strip(), COLOR_WORDPRESS))

    if post_action:
        if result.returncode == 0 and "REMOTE_POST_UPDATED" in stdout:
            publish_post(ssh_cfg, post_title, schedule_gmt)
        else:
            print(color_text("Not publishing/scheduling: the post's links weren't updated.", COLOR_WORDPRESS))

if __name__ == "__main__":
    main()