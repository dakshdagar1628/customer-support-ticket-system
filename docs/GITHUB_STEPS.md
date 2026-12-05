# Publishing the Project on GitHub (Windows, step by step)

## Before you start
- Install Git from https://git-scm.com/download/win (keep the default options).
- Have your GitHub account ready.
- Check the project folder has `README.md`, `requirements.txt`, `.gitignore`, `src/`, `data/`, `tests/`, `docs/` and `screenshots/`.
- Make sure no real or private data is in the folder.

## Step 1: Create an empty repository on GitHub
1. Go to https://github.com and click **New** (the green button).
2. Repository name: `customer-support-ticket-system`.
3. Choose **Public** (or Private if your mentor prefers).
4. **Do not** tick "Add a README" or ".gitignore". Your folder already has them.
5. Click **Create repository**. Keep the page open.

## Step 2: Tell Git who you are (first time only)
Open a terminal in the project folder and run:
```
git config --global user.name "Your Name"
git config --global user.email "your-email@example.com"
```

## Step 3: Upload the project
Run these one by one, inside the project folder:
```
git init
git add .
git status
```
Read the list. You should see your code, data and docs. You should **not** see `.venv`, `__pycache__` or `corrections.csv`. Then:
```
git commit -m "Week 3: support ticket classification and priority system"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/customer-support-ticket-system.git
git push -u origin main
```
Replace `YOUR-USERNAME` with your GitHub name. GitHub may ask you to sign in in the browser.

## Step 3b: If you get an error
| Message | What to do |
|---|---|
| `remote origin already exists` | `git remote remove origin`, then add it again |
| `failed to push` or `rejected` | You ticked "Add a README" in step 1. Run `git pull origin main --allow-unrelated-histories`, then `git push` |
| `not a git repository` | You are in the wrong folder. Open the terminal inside the project folder |
| Login window does not appear | Use a Personal Access Token as the password (GitHub, Settings, Developer settings) |

## Step 4: Check it online
Open your repository page and check:
- the README shows nicely
- screenshots appear (add them after you take them, see below)
- `data/tickets.csv` is there
- no `.venv` folder

## Step 5: Add screenshots later
Put the pictures in `screenshots/`, then:
```
git add .
git commit -m "Add screenshots"
git push
```

## Step 6: Test like a stranger (important)
In a different folder:
```
git clone https://github.com/YOUR-USERNAME/customer-support-ticket-system.git
cd customer-support-ticket-system
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```
If the app starts, your README setup steps are correct.

## Good habits
- Small commits with clear messages ("Add intake form", "Fix typo handling").
- Never commit passwords, real customer data or `.env` files.
- Update the README when you change something important.
