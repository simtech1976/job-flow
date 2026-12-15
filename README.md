# job-flow
Streamlit app that turns job-alert emails and job-board APIs into one ranked, tracked list



# SUPABASE INSTRUCT

1. Create the project
Go to supabase.com → Start your project → sign in with GitHub.
New project:
Name: job-flow
Database password: click Generate a password, then copy it somewhere safe, such as a password manager. You'll need it in step 2.
Region: West EU (London), the closest to you, which makes it faster.
Plan: Free
Click Create new project and wait a minute or two while it's set up.
2. Get the connection string
Click Connect at the top of the project page.
Pick the Session pooler option, not "Direct connection". Codespaces can't reach the direct address, because on the free plan it only works over IPv6, a newer network address type that Codespaces doesn't support.
Copy the URI. It looks like:
postgresql://postgres.abcdefghij:[YOUR-PASSWORD]@aws-0-eu-west-2.pooler.supabase.com:5432/postgres
Replace [YOUR-PASSWORD] with your password, and remove the square brackets too.

If the password contains symbols such as @ / # ?, they break the URL. The simplest fix is to go to Supabase → Project Settings → Database → Reset database password, and choose one with only letters and numbers.

3. Store it as a Codespaces secret
On GitHub: your job-flow repo → Settings → Secrets and variables → Codespaces → New repository secret.
Name: DATABASE_URL. Secret: the full connection string.
Click Add secret.

4. Test the connection
bash
source .venv/bin/activate
echo ${DATABASE_URL:0:30}
pip install "psycopg[binary]"
python -c "import psycopg,os; c=psycopg.connect(os.environ['DATABASE_URL']); print(c.e