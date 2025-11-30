import os, subprocess, shutil, sys
from flask import Flask, request, abort, jsonify
from git import Repo, GitCommandError

app = Flask(__name__)
SECRET = os.environ.get("SECRET_TOKEN","change_me_webhook_secret")
BASE_DOMAIN = os.environ.get("BASE_DOMAIN","prima.id")
WWW_ROOT = "/var/www"

def run_cmd(cmd, cwd=None):
    proc = subprocess.run(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return proc.returncode, proc.stdout, proc.stderr

@app.route("/payload", methods=["POST"])
def payload():
    token = request.headers.get("X-Hub-Signature") or request.headers.get("X-Gitea-Signature") or request.args.get("token")
    if SECRET and token != SECRET:
        # allow simple token via ?token= for Gitea webhook simplicity
        return abort(403, "Invalid secret")
    data = request.json or {}
    # Gitea push payload contains repository.full_name and ref
    repo = data.get("repository", {}).get("full_name") or data.get("repository", {}).get("name")
    if not repo:
        return jsonify({"ok": False, "reason": "no repo info"}), 400

    # create folder name using repo name (make safe)
    repo_name = repo.split("/")[-1]
    target_host = f"{repo_name}.{BASE_DOMAIN}"
    target_dir = os.path.join(WWW_ROOT, target_host)

    clone_url = data.get("repository", {}).get("clone_url") or data.get("repository", {}).get("html_url")
    # prefer SSH if available? use clone_url for HTTP
    if not clone_url:
        return jsonify({"ok": False, "reason": "no clone url"}), 400

    # if exists -> git pull, else git clone
    try:
        if os.path.isdir(target_dir) and os.path.isdir(os.path.join(target_dir, ".git")):
            repo_obj = Repo(target_dir)
            o = repo_obj.remotes.origin
            o.fetch()
            repo_obj.git.reset('--hard', 'origin/HEAD')
            repo_obj.git.clean('-xdf')
            # checkout default branch (HEAD)
            repo_obj.git.checkout('HEAD')
            action = "pulled"
        else:
            if os.path.exists(target_dir):
                shutil.rmtree(target_dir)
            os.makedirs(target_dir, exist_ok=True)
            Repo.clone_from(clone_url, target_dir)
            action = "cloned"
    except GitCommandError as e:
        return jsonify({"ok": False, "error": str(e)}), 500

    # optional: run post-deploy script if exists
    post = os.path.join(target_dir, "post-deploy.sh")
    if os.path.isfile(post):
        os.chmod(post, 0o755)
        code, out, err = run_cmd(f"./post-deploy.sh", cwd=target_dir)
    else:
        code, out, err = 0, "", ""

    # set ownership to host user (if desired) - skip for safety, assume docker host perms ok
    return jsonify({"ok": True, "repo": repo_name, "action": action, "post_code": code, "post_out": out, "post_err": err})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(sys.argv[-1]) if len(sys.argv)>1 else 9000)
