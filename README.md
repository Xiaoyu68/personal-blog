# 个人 Blog（Flask + JSON/Redis）

包含功能：
- 前台阅读：首页 + 文章详情
- 三个栏目：随笔写写、技术分享、摄影记录
- 后台管理 UI：发布、编辑、删除
- 文章封面图：支持自定义 URL 或直接上传到 Vercel Blob，不填自动使用默认封面
- 存储策略：本地开发用 `data/posts.json`，线上可切换 Upstash Redis 持久化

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

## 持久化（推荐：Upstash Redis）

不配置 Redis 时，Vercel 仍会使用临时文件系统，数据可能在重启后恢复为初始状态。

在 Vercel 项目中配置以下环境变量后，应用会自动改为 Redis 持久化：
- `UPSTASH_REDIS_REST_URL`
- `UPSTASH_REDIS_REST_TOKEN`
- `POSTS_KEY`（可选，默认：`personal_blog_posts`）

如果你用的是 Vercel KV 集成生成的变量名，也支持：
- `KV_REST_API_URL`
- `KV_REST_API_TOKEN`

说明：
- Redis key 第一次不存在时，会自动用 `data/posts.json` 进行初始化。
- 配置完环境变量后重新部署一次即可生效。
- 在后台管理页有“迁移 posts.json 到 Redis”按钮，可手动将 `data/posts.json` 一键覆盖同步到 Redis。

## 摄影图上传（Vercel Blob）

说明：
- Redis 只存文章数据和图片 URL，不存原始图片文件。
- 图片文件存储使用 Vercel Blob。

### 1) 在 Vercel 项目中创建 Blob
1. 打开 Vercel 项目页面
2. 进入 `Storage`
3. 创建一个 `Blob` Store 并连接到当前项目

### 2) 配置环境变量
通常连接 Blob 后，Vercel 会自动注入：
- `BLOB_READ_WRITE_TOKEN`

可选变量：
- `BLOB_PREFIX`（默认 `photos`，用于控制上传路径前缀）
- `MAX_IMAGE_SIZE_BYTES`（默认 `4500000`，约 4.5MB）

### 3) 重新部署
```bash
vercel --prod
```

### 4) 在后台使用上传
后台发布/编辑页可直接选择图片文件上传：
- 支持格式：JPG/PNG/WEBP/GIF
- 服务端上传建议不超过 4.5MB
- 上传成功后自动写入 `image_url`

如果你需要上传更大的图片，建议后续改为 Vercel Blob 的客户端直传方案。

## 数据结构

文章结构示例：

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
