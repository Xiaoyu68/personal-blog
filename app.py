from __future__ import annotations

import json
import os
import uuid
from datetime import datetime
from functools import wraps
from pathlib import Path
from typing import Any

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from upstash_redis import Redis
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

try:
    from vercel import blob as vercel_blob
except ImportError:
    vercel_blob = None

app = Flask(__name__)
app.secret_key = "local-dev-secret"

BASE_DIR = Path(__file__).resolve().parent
SEED_POSTS_FILE = BASE_DIR / "data" / "posts.json"
DATA_DIR = Path("/tmp/blog_data") if os.getenv("VERCEL") else BASE_DIR / "data"
POSTS_FILE = DATA_DIR / "posts.json"
SECTIONS = ["随笔写写", "技术分享", "摄影记录"]
SECTION_COVERS = {
    "随笔写写": "images/covers/photo.svg",
    "技术分享": "images/covers/tech.svg",
    "摄影记录": "images/covers/essay.svg",
}
ADMIN_USERNAME = "xiaoyud"
ADMIN_PASSWORD = "123456789"
POSTS_KEY = os.getenv("POSTS_KEY", "personal_blog_posts")
# Support both direct Upstash env names and Vercel KV integration names.
UPSTASH_REDIS_REST_URL = os.getenv("UPSTASH_REDIS_REST_URL") or os.getenv("KV_REST_API_URL")
UPSTASH_REDIS_REST_TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN") or os.getenv("KV_REST_API_TOKEN")
BLOB_READ_WRITE_TOKEN = os.getenv("BLOB_READ_WRITE_TOKEN", "").strip()
BLOB_PREFIX = os.getenv("BLOB_PREFIX", "photos").strip("/")
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
MAX_IMAGE_SIZE_BYTES = int(os.getenv("MAX_IMAGE_SIZE_BYTES", str(4_500_000)))

redis_client: Redis | None = None
if UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN:
    redis_client = Redis(url=UPSTASH_REDIS_REST_URL, token=UPSTASH_REDIS_REST_TOKEN)


def blob_is_configured() -> bool:
    return bool(BLOB_READ_WRITE_TOKEN and vercel_blob)


def upload_image_to_blob(file: FileStorage) -> str:
    if not blob_is_configured():
        raise ValueError("未配置 Vercel Blob，或未安装 vercel Python SDK。")
    if not file or not file.filename:
        raise ValueError("未选择图片文件。")

    content_type = (file.mimetype or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES:
        raise ValueError("仅支持 JPG/PNG/WEBP/GIF 图片。")

    file.stream.seek(0, 2)
    file_size = file.stream.tell()
    file.stream.seek(0)
    if file_size > MAX_IMAGE_SIZE_BYTES:
        raise ValueError("图片不能超过 10MB。")

    ext = ALLOWED_IMAGE_TYPES[content_type]
    clean_name = secure_filename(Path(file.filename).stem) or "image"
    object_name = f"{BLOB_PREFIX}/{datetime.now().strftime('%Y/%m')}/{clean_name}-{uuid.uuid4().hex[:12]}.{ext}"
    tmp_path = Path("/tmp") / f"upload-{uuid.uuid4().hex}.{ext}"
    file.save(tmp_path)
    try:
        uploaded = vercel_blob.upload_file(  # type: ignore[union-attr]
            local_path=str(tmp_path),
            path=object_name,
            access="public",
            token=BLOB_READ_WRITE_TOKEN,
        )
    finally:
        tmp_path.unlink(missing_ok=True)

    if isinstance(uploaded, dict):
        url = uploaded.get("url")
    else:
        url = getattr(uploaded, "url", None)
    if not url:
        raise ValueError("Vercel Blob 上传成功但未返回 URL。")
    return str(url)


def ensure_data_file() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not POSTS_FILE.exists():
        if SEED_POSTS_FILE.exists():
            POSTS_FILE.write_text(SEED_POSTS_FILE.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            POSTS_FILE.write_text("[]", encoding="utf-8")


def seed_posts_json() -> str:
    if SEED_POSTS_FILE.exists():
        return SEED_POSTS_FILE.read_text(encoding="utf-8")
    return "[]"


def ensure_store_initialized() -> None:
    if redis_client:
        stored = redis_client.get(POSTS_KEY)
        if stored is None:
            redis_client.set(POSTS_KEY, seed_posts_json())
        return
    ensure_data_file()


def load_posts() -> list[dict[str, Any]]:
    ensure_store_initialized()
    if redis_client:
        raw = redis_client.get(POSTS_KEY)
        if raw is None:
            return []
        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            data = []
    else:
        try:
            data = json.loads(POSTS_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = []
    if not isinstance(data, list):
        return []
    return data


def save_posts(posts: list[dict[str, Any]]) -> None:
    payload = json.dumps(posts, ensure_ascii=False, indent=2)
    if redis_client:
        redis_client.set(POSTS_KEY, payload)
        return
    ensure_data_file()
    POSTS_FILE.write_text(payload, encoding="utf-8")


def load_seed_posts() -> list[dict[str, Any]]:
    try:
        data = json.loads(seed_posts_json())
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    return data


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
        image_file = request.files.get("image_file")

        if image_file and image_file.filename:
            try:
                image_url = upload_image_to_blob(image_file)
            except Exception as exc:
                flash(f"图片上传失败：{exc}", "error")
                return render_template(
                    "admin_form.html",
                    mode="new",
                    sections=SECTIONS,
                    post=request.form,
                    section_covers=SECTION_COVERS,
                )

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


@app.route("/admin/migrate-seed-to-redis", methods=["POST"])
@admin_required
def admin_migrate_seed_to_redis():
    if not redis_client:
        flash("未配置 Redis，无法执行迁移。", "error")
        return redirect(url_for("admin_index"))

    seed_posts = load_seed_posts()
    save_posts(seed_posts)
    flash(f"迁移完成：已将 {len(seed_posts)} 篇文章同步到 Redis。", "success")
    return redirect(url_for("admin_index"))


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
        image_file = request.files.get("image_file")

        if image_file and image_file.filename:
            try:
                image_url = upload_image_to_blob(image_file)
            except Exception as exc:
                flash(f"图片上传失败：{exc}", "error")
                post_data = dict(post)
                post_data.update(request.form)
                return render_template(
                    "admin_form.html",
                    mode="edit",
                    sections=SECTIONS,
                    post=post_data,
                    section_covers=SECTION_COVERS,
                )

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
    ensure_store_initialized()
    app.run(debug=True)
