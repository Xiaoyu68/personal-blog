from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for

app = Flask(__name__)
app.secret_key = "local-dev-secret"

BASE_DIR = Path(__file__).resolve().parent
SEED_POSTS_FILE = BASE_DIR / "data" / "posts.json"
DATA_DIR = Path("/tmp/blog_data") if os.getenv("VERCEL") else BASE_DIR / "data"
POSTS_FILE = DATA_DIR / "posts.json"
SECTIONS = ["随笔写写", "技术分享", "个人随笔"]
SECTION_COVERS = {
    "随笔写写": "images/covers/photo.svg",
    "技术分享": "images/covers/tech.svg",
    "个人随笔": "images/covers/essay.svg",
}
ADMIN_USERNAME = "xiaoyud"
ADMIN_PASSWORD = "123456789"


def ensure_data_file() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not POSTS_FILE.exists():
        if SEED_POSTS_FILE.exists():
            POSTS_FILE.write_text(SEED_POSTS_FILE.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            POSTS_FILE.write_text("[]", encoding="utf-8")


def load_posts() -> list[dict[str, Any]]:
    ensure_data_file()
    try:
        data = json.loads(POSTS_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        data = []
    if not isinstance(data, list):
        return []
    return data


def save_posts(posts: list[dict[str, Any]]) -> None:
    ensure_data_file()
    POSTS_FILE.write_text(
        json.dumps(posts, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def sort_posts(posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(posts, key=lambda x: x.get("created_at", ""), reverse=True)


def find_post(post_id: str, posts: list[dict[str, Any]]) -> dict[str, Any] | None:
    return next((post for post in posts if post.get("id") == post_id), None)


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("admin_authed"):
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)

    return wrapped


@app.route("/")
def index():
    section = request.args.get("section", "全部")
    posts = sort_posts(load_posts())
    if section != "全部":
        posts = [post for post in posts if post.get("section") == section]
    return render_template(
        "index.html",
        posts=posts,
        sections=SECTIONS,
        current_section=section,
        section_covers=SECTION_COVERS,
    )


@app.route("/post/<post_id>")
def post_detail(post_id: str):
    post = find_post(post_id, load_posts())
    if not post:
        abort(404)
    return render_template("post_detail.html", post=post, section_covers=SECTION_COVERS)


@app.route("/admin")
@admin_required
def admin_index():
    posts = sort_posts(load_posts())
    return render_template("admin_list.html", posts=posts, section_covers=SECTION_COVERS)


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if session.get("admin_authed"):
        return redirect(url_for("admin_index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        next_url = request.args.get("next", "")
        safe_next = next_url if next_url.startswith("/admin") else url_for("admin_index")

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session["admin_authed"] = True
            flash("登录成功。", "success")
            return redirect(safe_next)

        flash("用户名或密码错误。", "error")

    return render_template("admin_login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_authed", None)
    flash("已退出登录。", "success")
    return redirect(url_for("index"))


@app.route("/admin/new", methods=["GET", "POST"])
@admin_required
def admin_new():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        section = request.form.get("section", "").strip()
        summary = request.form.get("summary", "").strip()
        content = request.form.get("content", "").strip()
        image_url = request.form.get("image_url", "").strip()

        if not title or section not in SECTIONS or not content:
            flash("标题、栏目和正文是必填项。", "error")
            return render_template(
                "admin_form.html",
                mode="new",
                sections=SECTIONS,
                post=request.form,
                section_covers=SECTION_COVERS,
            )

        posts = load_posts()
        now = datetime.now().isoformat(timespec="seconds")
        posts.append(
            {
                "id": str(uuid.uuid4()),
                "title": title,
                "section": section,
                "summary": summary,
                "content": content,
                "image_url": image_url,
                "created_at": now,
                "updated_at": now,
            }
        )
        save_posts(posts)
        flash("文章已发布。", "success")
        return redirect(url_for("admin_index"))

    return render_template(
        "admin_form.html",
        mode="new",
        sections=SECTIONS,
        post={},
        section_covers=SECTION_COVERS,
    )


@app.route("/admin/edit/<post_id>", methods=["GET", "POST"])
@admin_required
def admin_edit(post_id: str):
    posts = load_posts()
    post = find_post(post_id, posts)
    if not post:
        abort(404)

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        section = request.form.get("section", "").strip()
        summary = request.form.get("summary", "").strip()
        content = request.form.get("content", "").strip()
        image_url = request.form.get("image_url", "").strip()

        if not title or section not in SECTIONS or not content:
            flash("标题、栏目和正文是必填项。", "error")
            post_data = dict(post)
            post_data.update(request.form)
            return render_template(
                "admin_form.html",
                mode="edit",
                sections=SECTIONS,
                post=post_data,
                section_covers=SECTION_COVERS,
            )

        post["title"] = title
        post["section"] = section
        post["summary"] = summary
        post["content"] = content
        post["image_url"] = image_url
        post["updated_at"] = datetime.now().isoformat(timespec="seconds")

        save_posts(posts)
        flash("文章已更新。", "success")
        return redirect(url_for("admin_index"))

    return render_template(
        "admin_form.html",
        mode="edit",
        sections=SECTIONS,
        post=post,
        section_covers=SECTION_COVERS,
    )


@app.route("/admin/delete/<post_id>", methods=["POST"])
@admin_required
def admin_delete(post_id: str):
    posts = load_posts()
    remaining = [post for post in posts if post.get("id") != post_id]
    if len(remaining) == len(posts):
        abort(404)
    save_posts(remaining)
    flash("文章已删除。", "success")
    return redirect(url_for("admin_index"))


@app.template_filter("fmt_time")
def fmt_time(value: str) -> str:
    try:
        dt = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    return dt.strftime("%Y-%m-%d %H:%M")


if __name__ == "__main__":
    ensure_data_file()
    app.run(debug=True)
