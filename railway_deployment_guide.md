# Railway Deployment Guide

## Prerequisites
- Railway account (https://railway.app)
- GitHub account (to connect your repository)
- Telegram Bot Token
- PostgreSQL Database URL

## Deployment Steps

### 1. Prepare Your Repository
```bash
git add requirements.txt Procfile railway.json Dockerfile
git commit -m "Add Railway deployment files"
git push
```

### 2. Create Railway Project
- Go to https://railway.app/dashboard
- Click "New Project" → "Deploy from GitHub"
- Select your repository
- Click "Deploy"

### 3. Configure Environment Variables in Railway
In Railway dashboard, go to your project settings and add these variables:

```
TELEGRAM_BOT_TOKEN=your_telegram_token_here
DATABASE_URL=your_postgresql_url_here
ADMIN_USER_ID=your_admin_id
```

### 4. Database Setup (if using Railway PostgreSQL)
- In Railway, add a PostgreSQL plugin
- Copy the `DATABASE_URL` from the PostgreSQL service
- Paste it into your bot project's environment variables

### 5. Deploy
- Railway will automatically build and deploy when you push to GitHub
- Check logs: Dashboard → Your Project → Deployments → View Logs

## Environment Variables Needed

| Variable | Description | Example |
|----------|-------------|---------|
| `TELEGRAM_BOT_TOKEN` | Your Telegram bot token | `123456:ABCDEFghijklmnopqrst` |
| `DATABASE_URL` | PostgreSQL connection string | `postgresql://user:pass@host/db` |
| `ADMIN_USER_ID` | Your Telegram user ID for admin | `8026163028` |

## Troubleshooting

### Bot not responding
- Check logs in Railway dashboard
- Verify `TELEGRAM_BOT_TOKEN` is correct
- Ensure bot has proper permissions in groups/channels

### Database connection errors
- Verify `DATABASE_URL` format: `postgresql://username:password@host:port/database`
- Check database is accessible from Railway (no firewall blocks)
- Run migrations if needed

### Logs not showing
- Go to Railway dashboard → Your Project → Deployments
- Click on the latest deployment to see logs
- Check "View Logs" button

## Redeployment
After making code changes:
1. Commit and push to GitHub
2. Railway will automatically redeploy
3. Or manually trigger redeploy in Railway dashboard

## Important Notes
- ✅ Bot uses polling mode (compatible with Railway)
- ✅ Supports PostgreSQL database
- ✅ Runs 24/7 on Railway
- ✅ Auto-restarts on crash
