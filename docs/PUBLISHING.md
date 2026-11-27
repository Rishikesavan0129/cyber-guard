# Push everything to Git (for the presenter)

Run in your Ubuntu/WSL terminal. The folder is `~/setup/cyberguard`. The upload is about 130 MB because the model goes along (Git LFS handles it).

## 1. Prepare the folder
```bash
cd ~/setup/cyberguard
cp Dockerfile Dockerfile.local
unzip -o "/PATH/TO/cyberguard_repo_final.zip"
cp -r ~/setup/all/results ./results
git lfs version
```
If `git lfs version` says command not found: `sudo apt-get install git-lfs`.

## 2. Check what will be uploaded
```bash
git lfs install
git init
git add .
git status
git lfs ls-files
```
- `git status` must **not** show `.env`, `wheels/` or any `.zip`.
- `git lfs ls-files` must show `models/best/model.safetensors`.

## 3. Create an empty repository
On github.com (or gitlab.com), create a new repository with **no** README. Make it **public** so faculty can fork it, or add them as collaborators if it is private.

## 4. Push
```bash
git commit -m "CyberGuard: Tamil/Tanglish moderation prototype"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/cyberguard.git
git push -u origin main
```
Use your repository's address. When asked for a password, paste a personal access token (GitHub: Settings, Developer settings, Personal access tokens). The same commands work on GitLab with its address.

## 5. Tell faculty
Send the repository link. They follow the README: clone, create `.env`, `docker compose up --build`.

Note: free Git LFS plans have a monthly download limit. Check GitHub's current LFS limits if many people will clone.
