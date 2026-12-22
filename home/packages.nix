{ pkgs, ... }:
{
  home.packages = with pkgs; [
    ripgrep
    fd
    jq
    nixd
    nixfmt
    rsync
    tmux
    ncdu
    maven
    jdk25
    visualvm
    sublime-merge
    wiremix
    iproute2
    wireshark
    tcpdump
    noto-fonts
    # FHS-sandboxed apps such as Claude Desktop cannot see a non-NixOS host's
    # /usr/share/fonts, so the emoji font has to come from the profile too.
    noto-fonts-color-emoji
    (openssh.override { etcDir = "${builtins.placeholder "out"}/etc/ssh"; })
    github-cli
    xdg-utils
    mtr
    sshfs
    python3
    nodejs
    uv
    just
    # Sandboxing for commands run against untrusted code (e.g. by coding
    # agents): bwrap for namespaces, prlimit (util-linux) for rlimits.
    bubblewrap
    util-linux
    zip
    unzip
    file
    magic-wormhole
    wget
    openssl
    vim
    psmisc
    kdePackages.spectacle
    kdePackages.kcalc
    okteta
    meld
  ];
}
