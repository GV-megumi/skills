#!/usr/bin/env python3
"""Email CLI - Send and receive emails via SMTP/IMAP with SSL."""

import argparse
import email
import email.header
import email.utils
import imaplib
import json
import mimetypes
import os
import smtplib
import sys
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path


DEFAULT_CONFIG_PATH = os.path.expanduser("~/.email_cli.json")


def load_config_from_env():
    """Load config from environment variables (set by openclaw skills.entries.email.env)."""
    username = os.environ.get("EMAIL_USERNAME")
    password = os.environ.get("EMAIL_PASSWORD")
    smtp_host = os.environ.get("EMAIL_SMTP_HOST")
    imap_host = os.environ.get("EMAIL_IMAP_HOST")
    if not (username and password and smtp_host and imap_host):
        return None
    return {
        "smtp_host": smtp_host,
        "smtp_port": int(os.environ.get("EMAIL_SMTP_PORT", "465")),
        "imap_host": imap_host,
        "imap_port": int(os.environ.get("EMAIL_IMAP_PORT", "993")),
        "username": username,
        "password": password,
        "sender_name": os.environ.get("EMAIL_SENDER_NAME", ""),
        "default_download_path": os.environ.get("EMAIL_DOWNLOAD_PATH", "~/Downloads/email_attachments"),
    }


def load_config_from_file(config_path):
    """Load config from a JSON file."""
    path = Path(config_path).expanduser()
    if not path.exists():
        return None
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def get_default_config_candidates():
    """Return default config file candidates in precedence order."""
    return [
        Path.home() / ".email_cli.json",
        Path.home() / ".openclaw" / "skills" / ".email_cli.json",
        Path.cwd() / ".email_cli.json",
    ]


def get_config_candidates(config_path=None):
    """Return config file candidates in precedence order after env lookup."""
    candidates = []
    if config_path:
        candidates.append(Path(config_path).expanduser())
    candidates.extend(path.expanduser() for path in get_default_config_candidates())

    unique_candidates = []
    seen = set()
    for path in candidates:
        resolved = str(path)
        if resolved in seen:
            continue
        seen.add(resolved)
        unique_candidates.append(path)
    return unique_candidates


def load_config(config_path=None):
    """Load config from env first, then known config files in order."""
    config = load_config_from_env()
    if config:
        return config

    candidates = get_config_candidates(config_path)
    for candidate in candidates:
        config = load_config_from_file(candidate)
        if config:
            return config

    print("Error: No email configuration found.", file=sys.stderr)
    print("Option 1: Set environment variables:", file=sys.stderr)
    print("  EMAIL_SMTP_HOST, EMAIL_IMAP_HOST, EMAIL_USERNAME, EMAIL_PASSWORD", file=sys.stderr)
    print("Option 2: Create a config file in one of these locations:", file=sys.stderr)
    for candidate in candidates:
        print(f"  {candidate}", file=sys.stderr)
    print(json.dumps({
        "smtp_host": "smtp.example.com",
        "smtp_port": 465,
        "imap_host": "imap.example.com",
        "imap_port": 993,
        "username": "you@example.com",
        "password": "your-password",
        "sender_name": "Your Name",
        "default_download_path": "~/Downloads/email_attachments"
    }, indent=2, ensure_ascii=False), file=sys.stderr)
    sys.exit(1)


def _safe_decode(data, charset):
    """Decode bytes to str; fall back to utf-8/latin-1 when charset is unknown to Python (e.g. 'unknown-8bit')."""
    for cs in [charset, "utf-8", "latin-1"]:
        if not cs:
            continue
        try:
            return data.decode(cs, errors="replace")
        except LookupError:
            continue
    return data.decode("latin-1", errors="replace")


def decode_header_value(value):
    """Decode an email header value that may contain encoded words."""
    if value is None:
        return ""
    decoded_parts = email.header.decode_header(value)
    result = []
    for part, charset in decoded_parts:
        if isinstance(part, bytes):
            result.append(_safe_decode(part, charset))
        else:
            result.append(part)
    return "".join(result)


def decode_payload(part):
    """Decode email part payload to string."""
    payload = part.get_payload(decode=True)
    if payload is None:
        return ""
    return _safe_decode(payload, part.get_content_charset())


# ─── SEND ────────────────────────────────────────────────────────────────────

def cmd_send(args, config):
    # Determine body content
    body = args.body or ""
    if args.body_file:
        file_path = os.path.expanduser(args.body_file)
        if not os.path.exists(file_path):
            print(f"Error: Body file not found: {file_path}", file=sys.stderr)
            sys.exit(1)
        with open(file_path, "r", encoding="utf-8") as f:
            body = f.read()

    if not body:
        print("Error: No body provided. Use --body or --body-file.", file=sys.stderr)
        sys.exit(1)

    # Build message
    msg = MIMEMultipart()
    sender_name = config.get("sender_name", "")
    sender_addr = config["username"]
    if sender_name:
        msg["From"] = email.utils.formataddr((sender_name, sender_addr))
    else:
        msg["From"] = sender_addr

    to_list = [a.strip() for a in args.to.split(",")]
    msg["To"] = ", ".join(to_list)

    all_recipients = list(to_list)

    if args.cc:
        cc_list = [a.strip() for a in args.cc.split(",")]
        msg["Cc"] = ", ".join(cc_list)
        all_recipients.extend(cc_list)

    bcc_list = []
    if args.bcc:
        bcc_list = [a.strip() for a in args.bcc.split(",")]
        all_recipients.extend(bcc_list)

    msg["Subject"] = args.subject

    # Body
    subtype = "html" if args.html else "plain"
    msg.attach(MIMEText(body, subtype, "utf-8"))

    # Attachments
    if args.attach:
        for filepath in args.attach:
            filepath = os.path.expanduser(filepath)
            if not os.path.exists(filepath):
                print(f"Error: Attachment not found: {filepath}", file=sys.stderr)
                sys.exit(1)
            filename = os.path.basename(filepath)
            mime_type, _ = mimetypes.guess_type(filepath)
            with open(filepath, "rb") as f:
                part = MIMEApplication(f.read())
            part.add_header("Content-Disposition", "attachment", filename=filename)
            if mime_type:
                maintype, subtype = mime_type.split("/", 1)
                part.set_type(mime_type)
            msg.attach(part)

    # Send
    try:
        port = config.get("smtp_port", 465)
        host = config["smtp_host"]

        if port == 587:
            server = smtplib.SMTP(host, port, timeout=30)
            server.starttls()
        else:
            server = smtplib.SMTP_SSL(host, port, timeout=30)

        server.login(config["username"], config["password"])
        server.sendmail(sender_addr, all_recipients, msg.as_string())
        server.quit()
        print(f"Email sent to {', '.join(to_list)}")
        if args.cc:
            print(f"  CC: {args.cc}")
        if args.bcc:
            print(f"  BCC: {args.bcc}")
        if args.attach:
            print(f"  Attachments: {', '.join(os.path.basename(f) for f in args.attach)}")
    except Exception as e:
        print(f"Error sending email: {e}", file=sys.stderr)
        sys.exit(1)


# ─── INBOX ───────────────────────────────────────────────────────────────────

def cmd_inbox(args, config):
    try:
        imap = imaplib.IMAP4_SSL(config["imap_host"], config.get("imap_port", 993))
        imap.login(config["username"], config["password"])
        folder = args.folder or "INBOX"
        status, _ = imap.select(folder, readonly=True)
        if status != "OK":
            print(f"Error: Cannot open folder '{folder}'", file=sys.stderr)
            sys.exit(1)

        _, data = imap.search(None, "ALL")
        msg_nums = data[0].split()
        if not msg_nums:
            print("No emails found.")
            imap.logout()
            return

        limit = args.limit or 10
        recent = msg_nums[-limit:]
        recent.reverse()  # newest first

        print(f"{'#':>5}  {'Date':<20}  {'From':<30}  {'Subject':<40}  Attach")
        print("-" * 125)

        for seq in recent:
            _, msg_data = imap.fetch(seq, "(RFC822.HEADER)")
            raw = msg_data[0][1]
            msg = email.message_from_bytes(raw)

            date_str = msg.get("Date", "")
            parsed_date = email.utils.parsedate_to_datetime(date_str) if date_str else None
            date_display = parsed_date.strftime("%Y-%m-%d %H:%M") if parsed_date else "unknown"

            from_val = decode_header_value(msg.get("From", ""))
            subject_val = decode_header_value(msg.get("Subject", ""))

            # Truncate long fields
            if len(from_val) > 28:
                from_val = from_val[:27] + "…"
            if len(subject_val) > 38:
                subject_val = subject_val[:37] + "…"

            # Check for attachments via Content-Type header
            has_attach = "multipart/mixed" in msg.get("Content-Type", "")

            print(f"{seq.decode():>5}  {date_display:<20}  {from_val:<30}  {subject_val:<40}  {'Y' if has_attach else ''}")

        imap.logout()
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


# ─── READ ────────────────────────────────────────────────────────────────────

def cmd_read(args, config):
    try:
        imap = imaplib.IMAP4_SSL(config["imap_host"], config.get("imap_port", 993))
        imap.login(config["username"], config["password"])
        folder = args.folder or "INBOX"
        imap.select(folder, readonly=True)

        seq_num = str(args.seq_num).encode()
        _, msg_data = imap.fetch(seq_num, "(RFC822)")
        if not msg_data or msg_data[0] is None:
            print(f"Error: Email #{args.seq_num} not found.", file=sys.stderr)
            sys.exit(1)

        raw = msg_data[0][1]
        msg = email.message_from_bytes(raw)

        # Headers
        print(f"From:    {decode_header_value(msg.get('From', ''))}")
        print(f"To:      {decode_header_value(msg.get('To', ''))}")
        cc = msg.get("Cc")
        if cc:
            print(f"CC:      {decode_header_value(cc)}")
        print(f"Date:    {msg.get('Date', '')}")
        print(f"Subject: {decode_header_value(msg.get('Subject', ''))}")
        print("-" * 60)

        # Body and attachments
        body_text = ""
        body_html = ""
        attachments = []

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                disposition = str(part.get("Content-Disposition", ""))
                filename = part.get_filename()
                if filename:
                    filename = decode_header_value(filename)

                if "attachment" in disposition or filename:
                    attachments.append((filename or "unnamed", part))
                elif content_type == "text/plain":
                    body_text = decode_payload(part)
                elif content_type == "text/html":
                    body_html = decode_payload(part)
        else:
            content_type = msg.get_content_type()
            if content_type == "text/plain":
                body_text = decode_payload(msg)
            elif content_type == "text/html":
                body_html = decode_payload(msg)

        # Print body (prefer plain text)
        if body_text:
            print(body_text)
        elif body_html:
            print("[HTML content]")
            print(body_html)
        else:
            print("[No text content]")

        # Attachments info
        if attachments:
            print(f"\n{'─' * 60}")
            print(f"Attachments ({len(attachments)}):")
            for name, part in attachments:
                size = len(part.get_payload(decode=True) or b"")
                size_str = f"{size / 1024:.1f} KB" if size < 1024 * 1024 else f"{size / 1024 / 1024:.1f} MB"
                print(f"  - {name} ({size_str})")

            # Download if requested
            if args.download:
                download_path = args.download_path or config.get("default_download_path", "~/Downloads/email_attachments")
                download_path = os.path.expanduser(download_path)
                os.makedirs(download_path, exist_ok=True)

                for name, part in attachments:
                    data = part.get_payload(decode=True)
                    if data:
                        save_path = os.path.join(download_path, name)
                        # Avoid overwriting
                        if os.path.exists(save_path):
                            base, ext = os.path.splitext(name)
                            i = 1
                            while os.path.exists(save_path):
                                save_path = os.path.join(download_path, f"{base}_{i}{ext}")
                                i += 1
                        with open(save_path, "wb") as f:
                            f.write(data)
                        print(f"  Downloaded: {save_path}")

        imap.logout()
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


# ─── FOLDERS ─────────────────────────────────────────────────────────────────

def cmd_folders(args, config):
    try:
        imap = imaplib.IMAP4_SSL(config["imap_host"], config.get("imap_port", 993))
        imap.login(config["username"], config["password"])
        _, folder_list = imap.list()
        print("Available folders:")
        for item in folder_list:
            # Parse folder name from IMAP LIST response
            decoded = item.decode("utf-8", errors="replace")
            # Format: (flags) "delimiter" "name"
            parts = decoded.rsplit('"', 2)
            if len(parts) >= 2:
                folder_name = parts[-1].strip().strip('"')
                if not folder_name:
                    folder_name = parts[-2].strip().strip('"')
                print(f"  {folder_name}")
            else:
                print(f"  {decoded}")
        imap.logout()
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


# ─── MAIN ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Email CLI - Send and receive emails")
    parser.add_argument(
        "--config",
        help=(
            "Optional path to a config JSON file. "
            "If omitted, the CLI tries ~/.email_cli.json, ~/.openclaw/skills/.email_cli.json, then ./.email_cli.json."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # send
    p_send = subparsers.add_parser("send", help="Send an email")
    p_send.add_argument("--to", required=True, help="Recipient(s), comma-separated")
    p_send.add_argument("--cc", help="CC recipient(s), comma-separated")
    p_send.add_argument("--bcc", help="BCC recipient(s), comma-separated")
    p_send.add_argument("--subject", required=True, help="Email subject")
    p_send.add_argument("--body", help="Email body text")
    p_send.add_argument("--body-file", help="Read email body from file")
    p_send.add_argument("--html", action="store_true", help="Send body as HTML")
    p_send.add_argument("--attach", action="append", help="Attach file (can be repeated)")

    # inbox
    p_inbox = subparsers.add_parser("inbox", help="List recent emails")
    p_inbox.add_argument("--limit", type=int, default=10, help="Number of emails to show")
    p_inbox.add_argument("--folder", help="Mailbox folder (default: INBOX)")

    # read
    p_read = subparsers.add_parser("read", help="Read a specific email")
    p_read.add_argument("seq_num", type=int, help="Email sequence number from inbox listing")
    p_read.add_argument("--folder", help="Mailbox folder (default: INBOX)")
    p_read.add_argument("--download", action="store_true", help="Download attachments")
    p_read.add_argument("--download-path", help="Custom download path for attachments")

    # folders
    subparsers.add_parser("folders", help="List available mailbox folders")

    args = parser.parse_args()
    config = load_config(args.config)

    if args.command == "send":
        cmd_send(args, config)
    elif args.command == "inbox":
        cmd_inbox(args, config)
    elif args.command == "read":
        cmd_read(args, config)
    elif args.command == "folders":
        cmd_folders(args, config)


if __name__ == "__main__":
    main()
