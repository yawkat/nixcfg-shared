# Shared Nix configuration

This repository exports an opinionated Home Manager module containing my
portable shell and desktop preferences. Host identity, operating-system setup,
and machine-specific packages belong in the consuming configuration.

No license is granted for this repository.

## Flake output

- `homeManagerModules.default`: shared packages plus Git, VS Code, IntelliJ
  IDEA, JDKs, Zsh, Starship, SSH, Firefox, Chromium, Ghostty, GTK, KDE
  preferences, rootless Docker, and the personal GUI tools below, and the
  opt-in Claude and Codex setups below.

The package set includes unfree software, so consumers must enable
`nixpkgs.config.allowUnfree`.

Also exposed for building directly: `packages.<system>.{paste-cli,password-gui}`
and `overlays.default`.

### Packaged GUI tools

Built from source and installed by `homeManagerModules.default` on personal
machines (gated on `host.work`, see below):

- `paste-cli`: the [paste](https://github.com/yawkat/paste) CLI (`paste-cli`),
  with `wl-clipboard`, `libnotify`, and `xdg-utils` on its path. It ships a
  Spectacle *Export → Open With* entry (`image/png;image/jpeg`) and a Dolphin
  *Share via paste* service menu, so screenshots and files upload straight from
  Plasma. Named `paste-cli` so it does not shadow coreutils' `paste`. It is
  taken from the upstream flake's `cli` package (the `paste` input, with its
  own nixpkgs); `nix flake update paste` bumps it.
- `password-gui`: the Compose Multiplatform desktop app of the
  [password](https://github.com/yawkat/password-java) manager (x86_64 only, as
  it bundles Skiko's linux-x64 native libraries). It is taken from the upstream
  flake's `app` package (the `password-java` input, following our nixpkgs), which
  builds it with Gradle; `nix flake update password-java` bumps it.

`kdePackages.spectacle` is in the shared packages unconditionally, so it is on
every machine.

### Rootless Docker

Every machine, work ones included, gets a per-user Docker daemon as a
`systemd --user` service, so no root-equivalent `docker` group is needed. Its
data lives in `~/.local/share/docker`. `DOCKER_HOST` points at its socket for
shells and, through `environment.d`, for GUI apps, so the CLI and
Testcontainers work without further setup. A weekly user timer runs
`docker system prune --all`.

The host has to provide what an unprivileged user cannot: setuid
`newuidmap`/`newgidmap` and `/etc/subuid` and `/etc/subgid` ranges for the
user. NixOS does both by default for normal users. On other distributions,
install the `uidmap` package (Debian and Ubuntu) and check that the user has
subordinate ID ranges. Ubuntu 24.04 and later also restrict unprivileged user
namespaces through AppArmor, which blocks `rootlesskit` from the Nix store
unless it is given a profile.

Log out and back in after the first activation so `DOCKER_HOST` is set.

### SSH

`~/.ssh/config` is managed and only sets client defaults. Host entries are
machine-specific and go in `~/.ssh/config.local`, which it includes. On a
machine with a hand-written config, move it there before activating:
`mv ~/.ssh/config ~/.ssh/config.local` (otherwise activation moves it to
`~/.ssh/config.hm-backup`). The config is written as a real file rather than
a symlink into the Nix store, because ssh rejects a root-owned config inside
user namespaces that don't map root, such as sandboxed tools.

### Claude, Codex, and agent skills

- `host.claude.enable` (default `false`, so work machines stay without it)
  installs Claude Code (through `programs.claude-code`) and Claude Desktop,
  both from [llm-agents.nix](https://github.com/numtide/llm-agents.nix).
  Neither self-updates on Linux; `nix flake update llm-agents` bumps both.
  It also adds the [Claude in Chrome](https://claude.com/claude-in-chrome)
  extension to Chromium.
- `host.codex.enable` (default `false`) installs Codex CLI from nixpkgs
  (through `programs.codex`) and the ChatGPT desktop app from llm-agents.
  Enable it in the consuming Home Manager configuration with
  `host.codex.enable = true;`, including on work machines. Update nixpkgs for
  the CLI and `llm-agents` for the desktop app.
  It also lets `nix` run inside Codex's `workspace-write` sandbox: activation
  merges `sandbox_workspace_write.network_access = true` (needed for the nix
  daemon socket, and so it opens the network to sandboxed commands in
  general) and a writable `~/.cache/codex-nix` used as `NIX_CACHE_HOME` into
  `~/.codex/config.toml` (and the `config.toml` of each directory in
  `host.codex.extraHomes`, for launchers with their own `CODEX_HOME`), and it
  pins the user's `nixpkgs` flake registry entry to this flake's nixpkgs.
- `host.agentSkills` is the skill list shared by the coding agents (`name` →
  directory with a `SKILL.md`). Enabled Claude and Codex setups receive it
  automatically through their Home Manager `skills` options. Entries defined
  in the consuming configuration are added to the shared ones. External skills
  are pinned flake inputs, so `nix flake update <input>` bumps them; local ones
  live in `home/skills/`. Shared skills:
  - `security-audit`, from
    [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill).
  - `security-audit-diverse` (local): a `deep` security-audit run where every
    hunter assignment runs on two or three different strong models and the
    results are merged. On platforms other than Codex, a Codex model joins as
    a hunter through `codex exec` when the CLI is installed. It also reruns,
    once, any reconnaissance agent, coverage critic, or verifier that the
    platform's safety filter stopped.
  - `combined-review` (local): the agent's own code review at its maximum local
    setting and `security-audit-diverse`, plus Codex's built-in review on other
    platforms, run in parallel subagents.
  - `report-findings` (local): posts findings a review already produced on the
    GitHub pull request, as one review of short comments marked with 🤖 and
    checked against the existing discussion. Pre-existing issues go into a
    collapsed list, and security issues that must not be public are withheld.
    It names no tool, so it works with any review and any kind of GitHub
    access.

- `home/agent-context.md` is the global instructions both agents load
  (Claude's `CLAUDE.md`, Codex's `AGENTS.md`): run Nix commands one at a time,
  get missing tools from nixpkgs instead of skipping tests, and how other
  agents run the Codex CLI. Those use `$CODEX_AGENT_HOME` as `CODEX_HOME` when
  it is set, so a consuming configuration can point agents at a Codex home
  other than `~/.codex`.

The shared NixOS modules enable the llm-agents binary cache when any Home
Manager user enables Claude or Codex. Standalone Home Manager consumers manage
Nix daemon settings in their host configuration.

### Options

- `host.work` — mark the machine as a work computer (default `false`).
  Configuration that is only wanted on personal machines is left out when this
  is set: the personal-only Firefox addons (SponsorBlock and Reddit Enhancement
  Suite) and the packaged GUI tools above. Set it in the consuming Home Manager
  configuration:

  ```nix
  host.work = true;
  ```

- `host.promptColor` — Starship color of the `user@host` part of the prompt,
  so machines are easy to tell apart. Under the NixOS Home Manager module it
  defaults to a color picked by hashing `networking.hostName` (from blue,
  purple, yellow, orange, pink, and white); standalone Home Manager falls back
  to blue. Two hosts can hash to the same color, so set it explicitly when
  that happens. Any Starship color works:

  ```nix
  host.promptColor = "208";
  ```

- `host.idle` — the per-machine idle timeouts, all in seconds and all `null`
  by default, which means "never". Standby itself is not configurable: it is
  off everywhere, and the power button always shuts down.

  | Option | Default | Effect |
  | --- | --- | --- |
  | `host.idle.dimAfter` | `null` | Seconds before the screen dims (20–600000). |
  | `host.idle.screenOffAfter` | `null` | Seconds before the screen turns off (30–600000). |
  | `host.idle.lockAfter` | `null` | Seconds before the session locks (60–600000). |

  Leaving `lockAfter` at `null` sets `Autolock=false`, so a machine that should
  never lock needs no configuration at all. kscreenlocker stores its timeout as
  whole minutes, so `lockAfter` has to be a multiple of 60.

  ```nix
  host.idle = {
    dimAfter = 300;
    screenOffAfter = null;
    lockAfter = 900;
  };
  ```

- `host.panels.inputIndicator` — run the keyboard and mouse switch indicator
  described below (default `true`). Turn it off on machines that are never on
  the switch, such as laptops.

### Panel identity and input switch

Work machines (`host.work = true`) use dark purple panels. Non-work machines keep
standard gray Breeze Dark panels. The work theme reuses the installed Breeze
assets and recolors only the panel backgrounds.

An always-visible, solid green keyboard icon indicates that the Razer DeathAdder
V2 (`1532:0084`) and Das Keyboard (`24f0:0140`) are both connected. As soon as
either device appears, the icon turns amber with three dots in place of the
spacebar, confirming the switch before the other device finishes enumerating.
Amber also indicates that only one device remains connected after an unplug.
When neither device is present, the whole icon turns red and gains a bold
diagonal slash. The devices and colors are fixed. A graphical-session user service
updates the icon directly on USB connection/disconnection events, without reading
input events, playing sounds, or debouncing. It re-registers after Plasma restarts.

After applying Home Manager, run `systemctl --user restart input-indicator` to
apply an icon update without restarting the desktop or closing applications.
Initial panel settings can also be applied to the running shell through Plasma
scripting. Run `input-indicator --check` to print the current connection state
(`disconnected`, `partial`, or `connected`) without starting the tray application.

### Panel resource monitors

Every configured panel includes KDE's built-in system monitor widget twice
beside the system tray: a grid with one cell per CPU core, shaded by that
core's usage and refreshed every two seconds, and a single vertical bar for
physical memory usage. These are maintained as part of Plasma; the CPU grid
uses a copy of Plasma's colour grid face with the per-cell percentages
removed. Click a widget for details, or use its context menu to open the full Plasma System Monitor.
The shared module installs `plasma-systemmonitor` and the `ksystemstats` sensor
daemon and registers its upstream user service, including on non-NixOS hosts.
Apply Home Manager and log out and back in to load the declarative panel layout.

## Standalone Home Manager

Add this repository as an input, make its Nixpkgs and Home Manager inputs
follow the consumer, and import the module:

```nix
inputs.shared-config = {
  url = "github:yawkat/nixcfg-shared";
  inputs.nixpkgs.follows = "nixpkgs";
  inputs.home-manager.follows = "home-manager";
};

home-manager.lib.homeManagerConfiguration {
  inherit pkgs;
  modules = [
    inputs.shared-config.homeManagerModules.default
    ./home.nix
  ];
}
```

The consuming `home.nix` must set `home.username`, `home.homeDirectory`, and
`home.stateVersion`.

## NixOS with Home Manager

Use Home Manager as a NixOS module and import the shared module for the user:

```nix
modules = [
  home-manager.nixosModules.home-manager
  {
    home-manager.useGlobalPkgs = true;
    home-manager.users.my-user.imports = [
      shared-config.homeManagerModules.default
    ];
  }
];
```

System services, desktop sessions, and portals remain part of the NixOS host
configuration.

## NixOS system modules

This repository also exports reusable, host-agnostic `nixosModules` for full
NixOS machines. Host identity (hostname, disk device, networking, passwords,
`stateVersion`) is **not** part of these modules; a consuming per-host flake
supplies it.

- `nixosModules.default`: bootloader (systemd-boot), Nix flake settings and GC,
  locale, German (nodeadkeys) keyboard, zram swap, KDE Plasma 6 on Wayland
  (SDDM), PipeWire, two users with a Zsh login shell, and a btrfs
  blank-root impermanence setup that resets `/` on every boot while persisting
  `/nix`, `/home`, and `/persist`. The users: `yawkat`, the daily account with
  autologin, which runs untrusted code and can't administer anything (no
  wheel, su or polkit admin; the `networkmanager` group where NetworkManager
  runs), and `yawkat-admin`, the admin, used in its own session with the
  shared Home Manager module. Changes to the host flake reach the system
  through `review-deploy` there, from `~yawkat/nixcfg` into
  `~yawkat-admin/nixcfg`, which `/etc/nixos` points at.
- `nixosModules.diskLuksBtrfs`: a [disko](https://github.com/nix-community/disko)
  layout — GPT with an ESP plus a LUKS partition (interactive passphrase)
  holding a btrfs filesystem with `@root`, `@nix`, `@persist`, and `@home`
  subvolumes.
- `nixosModules.localPki`: client for the yawk.at local PKI
  ([device-ca](https://github.com/yawkat/device-ca)). Adds the internal CA to
  the system trust store and enrolls/renews the certificates listed in
  `services.localPki.certs`. Standalone: it does not need the desktop or
  impermanence, so servers and VMs can import it on its own.
- `nixosModules.backup`: nightly restic backup (weekly `restic check`) to the
  REST host at `backup.local.yawk.at`, into both its `local` and `b2`
  repositories. Authenticates with the local-PKI client certificate
  `backup@<hostName>.local.yawk.at`, which it enrolls itself (it imports
  `localPki`). Also standalone.
- `nixosModules.failureNotify`: push notifications through
  [ntfy](https://ntfy.sh) when a listed service fails, and for smartd warnings
  where smartd is enabled. `backup` imports it and lists its own units;
  `default` imports it and enables smartd. Also standalone.

Networking is intentionally left to the host: a wired machine wants static
`systemd-networkd`, a laptop wants NetworkManager, so each host configures its
own (and persists any NetworkManager connections under `/persist` itself).

### Options

Set these in the consuming host module:

- `host.disk.device` — whole-disk device the disko layout wipes and partitions
  (e.g. `/dev/nvme0n1`).

Backup and PKI (with `localPki`/`backup` imported):

- `services.localPki.enable` — required when importing `localPki` on its
  own; `backup` turns it on itself.
- `services.localPki.directory` — where CA and certificate state lives
  (default `/data/local-pki`). Must survive reboots: on an impermanent root,
  point it at `/persist`.
- `services.localPki.certs` — `{ cn, group, reload }` entries to enroll.
- `services.backup` — a list of `{ namespace, directories, excludes }`.
  `namespace` defaults to the hostname and must match a repository on the
  backup host. The restic repository password is loaded as the systemd
  credential `backup-password-<namespace>`: a credential passed to the system
  (e.g. injected by a hypervisor via SMBIOS), or otherwise a root-only file
  `/etc/credstore/backup-password-<namespace>`. On an impermanent root, persist
  `/etc/credstore`.
- `services.backupClient.cacheDir` — restic cache (default
  `/var/lib/restic-backup-cache`). Persist it on an impermanent root.
- `services.failureNotify.units` — services that notify when they fail (the
  backup units are added automatically). The ntfy topic URL, e.g.
  `https://ntfy.sh/<topic>`, is loaded as the systemd credential
  `failure-notify-url`, found like the backup password. On the free ntfy.sh
  tier the topic name is the only access control, so pick a long random one.
- `services.failureNotify.command` (read-only) — the `failure-notify TITLE
  [MESSAGE]` script, message from stdin if not given, for other configuration
  to send notifications with. It needs root, or the credential loaded into the
  calling unit.

### Consuming flake

The consumer imports the shared modules alongside its own `disko`,
`impermanence`, and `home-manager` inputs (the shared flake does not force
these on consumers):

```nix
nixpkgs.lib.nixosSystem {
  system = "x86_64-linux";
  modules = [
    disko.nixosModules.disko
    impermanence.nixosModules.impermanence
    home-manager.nixosModules.home-manager
    shared-config.nixosModules.default
    shared-config.nixosModules.diskLuksBtrfs
    ./hosts/<host>.nix
  ];
}
```

The per-host module sets `networking.hostName`, `host.disk.device`, networking,
`time.timeZone`, `system.stateVersion`, `yawkat`'s password, and wires the shared
Home Manager module for `yawkat`. `yawkat-admin`'s password is read from
`/persist/passwords/yawkat-admin` (`mkpasswd -m sha-512`), which has to exist
before the first rebuild: without it, nobody but root can administer the
machine.

The blank-root impermanence setup expects a read-only `@root-blank` btrfs
snapshot to exist as a sibling of `@root`; create it once at install time, after
disko has formatted the disk, from the btrfs top-level subvolume:

```sh
mount -o subvol=/ /dev/mapper/cryptroot /mnt/btrfs-top
btrfs subvolume snapshot -r /mnt/btrfs-top/@root /mnt/btrfs-top/@root-blank
umount /mnt/btrfs-top
```

Future system-wide settings can be published as additional `nixosModules`
without changing the Home Manager interface.
