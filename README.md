# 个人 Blog（Flask + JSON）

包含功能：
- 前台阅读：首页 + 文章详情
- 三个栏目：随笔写写、技术分享、个人随笔
- 后台管理 UI：发布、编辑、删除
- 文章封面图：支持自定义 URL，不填自动使用栏目默认封面
- 数据存储：`data/posts.json`（无需数据库）

## 运行方式

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

启动后访问：
- 前台：`http://127.0.0.1:5000/`
- 后台：`http://127.0.0.1:5000/admin`

## Admin 登录

- 用户名：`xiaoyud`
- 密码：`123456789`

## 部署到 Vercel

1. 安装并登录 Vercel CLI
```bash
npm i -g vercel
vercel login
```

2. 在项目根目录执行部署
```bash
vercel
```

3. 生产发布
```bash
vercel --prod
```

说明：
- 项目已包含 `vercel.json` 和 `api/index.py`，可直接部署 Flask 应用。
- Vercel 是无状态 Serverless 环境，JSON 数据会写到 `/tmp`，仅临时有效（实例重启后可能丢失）。
- 如果你要长期保留后台发布内容，需要改成外部持久化存储（如 Vercel KV / Postgres / Supabase）。

## 数据结构

文章存储在 `data/posts.json`，每篇文章结构示例：

```json
{
  "id": "uuid",
  "title": "标题",
  "section": "随笔写写",
  "summary": "摘要",
  "image_url": "https://example.com/cover.jpg",
  "content": "正文",
  "created_at": "2026-02-15T12:00:00",
  "updated_at": "2026-02-15T12:00:00"
}
```
