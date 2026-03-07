#!/usr/bin/env python3
"""定时检查 GitHub bounty 相关 issue / 项目并邮件通知。"""

from __future__ import annotations

import json
import os
import smtplib
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, List, Set

import requests
from dotenv import load_dotenv


STATE_FILE = Path("seen_items.json")
GITHUB_API = "https://api.github.com"


@dataclass
class Config:
    github_token: str
    email_user: str
    email_pass: str
    to_email: str
    smtp_server: str
    smtp_port: int
    check_interval_minutes: int
    lookback_hours: int
    max_results: int


def load_config() -> Config:
    load_dotenv()

    required = {
        "GITHUB_TOKEN": os.getenv("GITHUB_TOKEN", "").strip(),
        "EMAIL_USER": os.getenv("EMAIL_USER", "").strip(),
        "EMAIL_PASS": os.getenv("EMAIL_PASS", "").strip(),
        "TO_EMAIL": os.getenv("TO_EMAIL", "").strip(),
    }
    missing = [k for k, v in required.items() if not v]
    if missing:
        raise ValueError(f"缺少必填配置: {', '.join(missing)}")

    return Config(
        github_token=required["GITHUB_TOKEN"],
        email_user=required["EMAIL_USER"],
        email_pass=required["EMAIL_PASS"],
        to_email=required["TO_EMAIL"],
        smtp_server=os.getenv("SMTP_SERVER", "smtp.gmail.com").strip(),
        smtp_port=int(os.getenv("SMTP_PORT", "587")),
        check_interval_minutes=int(os.getenv("CHECK_INTERVAL_MINUTES", "30")),
        lookback_hours=int(os.getenv("LOOKBACK_HOURS", "24")),
        max_results=int(os.getenv("MAX_RESULTS", "20")),
    )


def load_seen() -> Set[str]:
    if not STATE_FILE.exists():
        return set()
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data.get("seen", []))
    except Exception:
        return set()


def save_seen(seen: Set[str]) -> None:
    STATE_FILE.write_text(
        json.dumps({"seen": sorted(seen)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def github_headers(token: str) -> Dict[str, str]:
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "github-bounty-notifier",
    }


def search_issues(config: Config, since: datetime) -> List[Dict[str, str]]:
    query = (
        '(bounty OR "bug bounty" OR "security bounty" OR reward) '
        "in:title,body is:public"
        f" created:>={since.date().isoformat()}"
    )
    params = {
        "q": query,
        "sort": "created",
        "order": "desc",
        "per_page": str(config.max_results),
    }
    resp = requests.get(
        f"{GITHUB_API}/search/issues",
        headers=github_headers(config.github_token),
        params=params,
        timeout=30,
    )
    resp.raise_for_status()

    items = []
    for x in resp.json().get("items", []):
        items.append(
            {
                "id": f"issue:{x['id']}",
                "title": x.get("title", ""),
                "url": x.get("html_url", ""),
                "created_at": x.get("created_at", ""),
                "type": "Issue/PR",
                "source": x.get("repository_url", ""),
            }
        )
    return items


def search_repositories(config: Config, since: datetime) -> List[Dict[str, str]]:
    query = (
        '(bounty OR "bug bounty" OR "security" OR reward) '
        "in:name,description,readme is:public"
        f" created:>={since.date().isoformat()}"
    )
    params = {
        "q": query,
        "sort": "updated",
        "order": "desc",
        "per_page": str(config.max_results),
    }
    resp = requests.get(
        f"{GITHUB_API}/search/repositories",
        headers=github_headers(config.github_token),
        params=params,
        timeout=30,
    )
    resp.raise_for_status()

    items = []
    for x in resp.json().get("items", []):
        items.append(
            {
                "id": f"repo:{x['id']}",
                "title": x.get("full_name", ""),
                "url": x.get("html_url", ""),
                "created_at": x.get("created_at", ""),
                "type": "Repository",
                "source": x.get("description", "") or "",
            }
        )
    return items


def format_email(items: List[Dict[str, str]]) -> str:
    lines = ["发现新的 GitHub bounty 相关条目：", ""]
    for idx, it in enumerate(items, 1):
        lines.extend(
            [
                f"{idx}. [{it['type']}] {it['title']}",
                f"   链接: {it['url']}",
                f"   创建时间: {it['created_at']}",
                f"   备注: {it['source']}",
                "",
            ]
        )
    return "\n".join(lines)


def send_email(config: Config, subject: str, body: str) -> None:
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = config.email_user
    msg["To"] = config.to_email

    with smtplib.SMTP(config.smtp_server, config.smtp_port, timeout=30) as server:
        server.starttls()
        server.login(config.email_user, config.email_pass)
        server.send_message(msg)


def check_once(config: Config, seen: Set[str]) -> int:
    since = datetime.now(timezone.utc) - timedelta(hours=config.lookback_hours)
    found = search_issues(config, since) + search_repositories(config, since)

    new_items = [x for x in found if x["id"] not in seen]
    if not new_items:
        print(f"[{datetime.now().isoformat(timespec='seconds')}] 没有新条目")
        return 0

    subject = f"[GitHub Bounty] 新增 {len(new_items)} 条"
    body = format_email(new_items)
    send_email(config, subject, body)

    for it in new_items:
        seen.add(it["id"])
    save_seen(seen)

    print(f"[{datetime.now().isoformat(timespec='seconds')}] 已发送 {len(new_items)} 条通知")
    return len(new_items)


def main() -> int:
    try:
        config = load_config()
    except Exception as exc:
        print(f"配置错误: {exc}")
        return 2

    seen = load_seen()
    print(
        f"启动成功，每 {config.check_interval_minutes} 分钟检查一次，"
        f"去重库大小: {len(seen)}"
    )

    while True:
        try:
            check_once(config, seen)
        except requests.HTTPError as exc:
            print(f"GitHub API 错误: {exc}")
        except Exception as exc:
            print(f"运行错误: {exc}")

        time.sleep(config.check_interval_minutes * 60)


if __name__ == "__main__":
    sys.exit(main())
