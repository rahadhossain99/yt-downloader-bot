# 🎬 YouTube Downloader Telegram Bot

বাংলা ইন্টারফেসসহ আধুনিক **YouTube ভিডিও ও MP3 অডিও ডাউনলোডার টেলিগ্রাম বট**। এতে `FFmpeg`-সহ `Dockerfile` এবং বিল্ট-ইন Keep-Alive সার্ভার থাকায় মোবাইল থেকেই একদম ফ্রিতে **Render.com**, **Hugging Face Spaces**, বা **Koyeb**-এ হোস্ট করা যায়।

## ✨ ফিচারসমূহ
- 📹 **মাল্টি-কোয়ালিটি ভিডিও:** 360p, 480p, 720p HD, 1080p Full HD (MP4)
- 🎵 **MP3 অডিও:** 192kbps হাই-কোয়ালিটি অডিও কনভার্সন
- 🖼️ **প্রিভিউ কার্ড:** ভিডিওর থাম্বনেইল, চ্যানেল নাম ও সময়কালসহ ইনলাইন বাটন
- 🧹 **অটো-ক্লিনআপ:** প্রতিবার ডাউনলোডের পর টেম্পোরারি ফাইল নিজেই মুছে ফেলে
- 🌐 **ফ্রি ক্লাউড রেডি:** বিল্ট-ইন HTTP হেলথ সার্ভার + `Dockerfile` + `render.yaml`

---

## 📱 মোবাইল দিয়ে ফ্রিতে হোস্ট করার নিয়ম (Render.com — কোনো কার্ড লাগবে না)

### ধাপ ১: Telegram Bot Token তৈরি করুন
1. Telegram-এ **@BotFather** ওপেন করে `/newbot` পাঠান।
2. বটের নাম ও ইউজারনেম দিলে একটি **API Token** পাবেন—সেটি কপি করে রাখুন।

### ধাপ ২: Render.com-এ ডিপ্লয় করুন
1. মোবাইলের ব্রাউজার থেকে [render.com](https://render.com) এ গিয়ে **Sign in with GitHub** করুন।
2. **New +** → **Web Service** সিলেক্ট করুন এবং আপনার `yt-downloader-bot` রিপোজিটরি কানেক্ট করুন।
3. **Runtime:** `Docker` এবং **Instance Type:** `Free` সিলেক্ট করুন।
4. নিচে **Environment Variables**-এ ক্লিক করে যোগ করুন:
   - **Key:** `BOT_TOKEN`
   - **Value:** আপনার BotFather থেকে পাওয়া টোকেন
5. **Create Web Service** বাটনে ট্যাপ করুন—২–৩ মিনিটের মধ্যে বট লাইভ হয়ে যাবে!

### ধাপ ৩: ২৪/৭ চালু রাখতে (ঐচ্ছিক, একদম ফ্রি)
Render-এর ফ্রি সার্ভার ১৫ মিনিট নিষ্ক্রিয় থাকলে স্লিপ মোডে যায়। এটি ২৪ ঘণ্টা চালু রাখতে [cron-job.org](https://cron-job.org) বা [uptimerobot.com](https://uptimerobot.com)-এ গিয়ে আপনার Render ওয়েবসাইটের URL (`https://your-bot-name.onrender.com`) দিয়ে প্রতি ১০ মিনিট পরপর পিং (GET request) সেট করে দিন।
