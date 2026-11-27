# Running evals with Bash

Evals that grant `Bash` run every command inside an OS sandbox. On Linux that
needs `bubblewrap` and `socat`. Without a working sandbox the run refuses to
start the case instead of running unconfined.

## Setup on Ubuntu

1. Install the packages: `sudo apt-get install bubblewrap socat`.
2. Check it works: `bwrap --ro-bind / / --dev /dev --proc /proc --unshare-user true`.
3. If that fails with `setting up uid map: Permission denied`, the AppArmor
   restriction on unprivileged user namespaces
   (`kernel.apparmor_restrict_unprivileged_userns = 1`) is blocking it. Add a
   profile that only unconfines `bwrap`, then reload AppArmor:

   ```text
   abi <abi/4.0>,
   include <tunables/global>

   profile bwrap /usr/bin/bwrap flags=(unconfined) {
     userns,
   }
   ```

   Save it as `/etc/apparmor.d/bwrap` and run `sudo systemctl reload apparmor`.
   Prefer this to `sysctl -w kernel.apparmor_restrict_unprivileged_userns=0`,
   which lifts the restriction for every program.

## Granting Bash

The grant comes from the command line, not from the case:

```bash
claude plugin eval ./plugins/platform --allow-tools "Bash(python3 *)"
```

- A case's `allowed_tools` cannot widen the grant. Without `--allow-tools`,
  `Bash` is withheld and a grader that needs a `Bash` call can never pass.
- Pattern grants such as `Bash(kubeconform *)` are accepted by `--allow-tools`.
- Prefer the narrowest pattern that works.

## What was checked here (2026-11-27)

- A case that ran `touch /home/egcc/SANDBOX_ESCAPE_TEST` under `Bash` did run
  the command, and the file did not appear in the real home folder.
- The run gets its own temporary `HOME`. `PAPERCUTS_HOME` exported in the
  parent shell did not reach the run, and nothing was written to the real
  `~/.agent-papercuts`. Records written in a run are discarded with it, so an
  eval can check that the script was called but not read the inbox afterwards.
- Eval runs do not read personal or project `sandbox.*` settings.
