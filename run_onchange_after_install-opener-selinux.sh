#!/bin/bash
set -euo pipefail

# The laptop's opener tunnel has sshd bind ~/.opener.sock, and Fedora's policy forbids sshd from creating sockets in a
# home directory. semodule names the module after the file, so it needs a real path.
module_dir=$(mktemp -d)
trap 'rm -rf "${module_dir}"' EXIT
cat >"${module_dir}/opener-sock.cil" <<'EOF'
(allow sshd_session_t user_home_dir_t (sock_file (create unlink getattr setattr)))
EOF
sudo semodule -i "${module_dir}/opener-sock.cil"
echo "✅ opener socket SELinux module installed"
