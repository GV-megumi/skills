---
name: email
description: Use when the user wants to send an email, notify someone by email, check a mailbox, read a message, or download an email attachment with SMTP/IMAP from the command line.
---

# Email Skill

Use `{baseDir}/scripts/email_cli.py` for SMTP/IMAP email tasks.

## Use this for

- sending email
- checking recent mail
- reading a message by sequence number
- downloading attachments
- listing mailbox folders

## Do not use this for

This CLI does not directly support reply, forward, delete, search, or unread-only filters. If the user needs one of those, say so instead of guessing.

## Rules

- Do not guess recipients, subject, body, or attachments.
- If sending details are incomplete, ask first.
- For mailbox inspection, start with `inbox` unless the user already gave a sequence number.
- Use `--download` only when the user wants files saved locally.

## Commands

```bash
python {baseDir}/scripts/email_cli.py <command> [options]
```

- `send`
- `inbox`
- `read <seq_num>`
- `folders`

## Common workflows

### Send email

Confirm recipient, subject, body, and attachments before sending.

```bash
python {baseDir}/scripts/email_cli.py send \
  --to "recipient@example.com" \
  --subject "Hello" \
  --body "This is the email body"
```

With CC, BCC, and attachments:

```bash
python {baseDir}/scripts/email_cli.py send \
  --to "main@example.com" \
  --cc "cc1@example.com,cc2@example.com" \
  --bcc "bcc@example.com" \
  --subject "Report" \
  --body "See attached" \
  --attach report.pdf \
  --attach data.xlsx
```

HTML from file:

```bash
python {baseDir}/scripts/email_cli.py send \
  --to "recipient@example.com" \
  --subject "Monthly Report" \
  --body-file report.html \
  --html
```

### Check mailbox

List recent mail first to get sequence numbers:

```bash
python {baseDir}/scripts/email_cli.py inbox
```

More mail or another folder:

```bash
python {baseDir}/scripts/email_cli.py inbox --limit 30
python {baseDir}/scripts/email_cli.py inbox --folder "Sent"
```

### Read message or download attachments

```bash
python {baseDir}/scripts/email_cli.py read 5
python {baseDir}/scripts/email_cli.py read 5 --download
python {baseDir}/scripts/email_cli.py read 5 --download --download-path ./my_folder
```

### List folders

```bash
python {baseDir}/scripts/email_cli.py folders
```

## Output

- `send`: success or failure message
- `inbox`: table with sequence number, date, sender, subject, attachment flag
- `read`: headers, body, attachment list
- exit code `0` on success, `1` on error
