{
  description = "yawkat's shared Home Manager configuration";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";
    # Not used here. Consumers follow it for the odd package they need newer
    # than the stable release, so it goes through the cooldown of this
    # repository's flake update. Unlike the stable nixpkgs, it is not exempt:
    # the packages taken from it are usually not network-exposed, so their
    # security fixes are less urgent.
    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";
    home-manager = {
      url = "github:nix-community/home-manager/release-26.11";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    plasma-manager = {
      url = "github:nix-community/plasma-manager";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
    };
    # Used only to evaluate the nixosModules in CI. Consumers supply their own
    # disko and impermanence inputs.
    disko = {
      url = "github:nix-community/disko";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    impermanence = {
      url = "github:nix-community/impermanence";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
    };
    # Source of the agent desktop apps and Claude Code (home/{claude,codex}.nix).
    # Deliberately NOT following our nixpkgs: upstream only builds
    # against nixpkgs-unstable and states that a stable branch will break
    # eventually. The second nixpkgs evaluation is the price for getting the
    # combination they test and cache, and it is only paid on machines that
    # set host.claude.enable or host.codex.enable.
    llm-agents.url = "github:numtide/llm-agents.nix";
    # Agent skills, exposed as host.agentSkills by home/agent-skills.nix.
    security-audit-skill = {
      url = "github:cloudflare/security-audit-skill";
      flake = false;
    };
    # Source of password-gui (home/gui-tools.nix) and of the NixOS module for
    # its security key helper (nixos/password-uhid.nix). Upstream builds it with
    # Gradle and ships the package in its own flake, including the pinned
    # dependency set, so we use that instead of packaging it here.
    password-java = {
      url = "github:yawkat/password-java";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    # Source of paste-cli (home/gui-tools.nix). Not following our nixpkgs:
    # the hash of its Maven dependency download depends on the Maven version,
    # and upstream keeps it in step with the nixpkgs in its own flake.lock.
    paste.url = "github:yawkat/paste";
    # Source of the local PKI client, cert-request (nixos/local-pki.nix).
    # Only the Python client is used here, so following our nixpkgs is safe;
    # the server's pinned Gradle dependencies aren't built.
    device-ca = {
      url = "github:yawkat/device-ca";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    # Not used here. A faster Nix evaluator, which goliath-nixos evaluates its
    # hosts with; following it from here puts it through this repository's
    # cooldown. Not following our nixpkgs: it builds against the nixpkgs in its
    # own flake.lock.
    iets.url = "github:numtide/iets";
    # BOSL2 OpenSCAD library (home/gui-tools.nix). Not packaged in nixpkgs;
    # upstream tags every commit on master, so tracking the branch is
    # equivalent to tracking releases.
    bosl2 = {
      url = "github:BelfrySCAD/BOSL2";
      flake = false;
    };
  };

  outputs =
    {
      self,
      nixpkgs,
      home-manager,
      plasma-manager,
      disko,
      impermanence,
      llm-agents,
      security-audit-skill,
      password-java,
      paste,
      device-ca,
      bosl2,
      ...
    }:
    let
      forAllSystems = nixpkgs.lib.genAttrs [
        "x86_64-linux"
        "aarch64-linux"
      ];
    in
    {
      homeManagerModules.default = {
        imports = [
          plasma-manager.homeModules.plasma-manager
          ./home
          (import ./home/gui-tools.nix {
            inherit
              password-java
              paste
              bosl2
              ;
          })
          (import ./home/agent-skills.nix { inherit security-audit-skill; })
          (import ./home/claude.nix { inherit llm-agents; })
          (import ./home/codex.nix { inherit llm-agents nixpkgs; })
        ];
      };

      nixosModules = {
        # Needs Home Manager's NixOS module, for yawkat-admin's session
        default = {
          imports = [
            ./nixos
            (import ./nixos/admin { homeModule = self.homeManagerModules.default; })
            # services.password-uhid, for nixos/password-uhid.nix
            password-java.nixosModules.default
          ];
        };
        diskLuksBtrfs = ./nixos/disk.nix;
        # Standalone, so servers and VMs can use them without the desktop.
        # `localPki` and `backup` are not part of `default`; `failureNotify` is.
        # `backup` imports `localPki` and `failureNotify`.
        localPki =
          { lib, pkgs, ... }:
          {
            # backup imports this too; the key lets the module system dedupe the
            # two imports, which would otherwise define the package twice
            key = "nixcfg-shared#nixosModules.localPki";
            imports = [ ./nixos/local-pki.nix ];
            services.localPki.package =
              lib.mkDefault
                device-ca.packages.${pkgs.stdenv.hostPlatform.system}.cert-request;
          };
        failureNotify = ./nixos/failure-notify.nix;
        backup = {
          imports = [
            ./nixos/backup.nix
            self.nixosModules.localPki
          ];
        };
      };

      # review-deploy, the reviewed deploy of a checkout that an untrusted
      # account proposes changes to (pkgs/review-deploy). Called with the
      # host's pkgs and its checkout, proposals repository and deploy commands.
      lib.mkReviewDeploy = args: import ./pkgs/review-deploy args;

      overlays.default = final: _prev: {
        paste-cli = paste.packages.${final.stdenv.hostPlatform.system}.cli;
        input-indicator = final.callPackage ./pkgs/input-indicator.nix { };
        browser-harness = final.callPackage ./pkgs/browser-harness.nix { };
        inherit (device-ca.overlays.default final _prev) cert-request;
      };

      packages = forAllSystems (
        system:
        let
          pkgs = import nixpkgs {
            inherit system;
            config.allowUnfree = true;
            overlays = [ self.overlays.default ];
          };
        in
        {
          inherit (pkgs)
            paste-cli
            cert-request
            input-indicator
            browser-harness
            ;
        }
        # password-gui bundles x86_64-only Skiko native libraries.
        // nixpkgs.lib.optionalAttrs (system == "x86_64-linux") {
          password-gui = password-java.packages.${system}.app;
        }
      );

      checks = forAllSystems (
        system:
        let
          pkgs = import nixpkgs {
            inherit system;
            config.allowUnfree = true;
          };
          mkTestHome =
            extra:
            home-manager.lib.homeManagerConfiguration {
              inherit pkgs;
              modules = [
                self.homeManagerModules.default
                {
                  home.username = "test-user";
                  home.homeDirectory = "/home/test-user";
                  home.stateVersion = "26.05";
                }
                extra
              ];
            };
          testHome = mkTestHome { };
          # Both sides of host.work must keep evaluating.
          testHomeWork = mkTestHome {
            host.work = true;
            host.codex.enable = true;
          };
          # Likewise for host.idle: the default is "never dim, never lock", so
          # the timeout branch needs a check of its own.
          testHomeIdle = mkTestHome {
            host.idle = {
              dimAfter = 300;
              screenOffAfter = 600;
              lockAfter = 900;
            };
          };
          # Evaluate the system modules end to end so CI catches option
          # breakage. Dummy device/hostname only — no real host identity.
          testSystem =
            (nixpkgs.lib.nixosSystem {
              inherit system;
              modules = [
                disko.nixosModules.disko
                impermanence.nixosModules.impermanence
                home-manager.nixosModules.home-manager
                self.nixosModules.default
                self.nixosModules.diskLuksBtrfs
                {
                  host.disk.device = "/dev/vda";
                  host.backupDrives.sample = {
                    address = "10.0.0.1";
                    subsystemNqn = "nqn.2026-09.example:sample";
                    hostNqn = "nqn.2026-09.example:ci";
                  };
                  networking.hostName = "ci";
                  boot.loader.grub.enable = false;
                  system.stateVersion = "26.05";
                  # As the hosts set it
                  home-manager.useGlobalPkgs = true;
                  home-manager.useUserPackages = true;
                }
              ];
            }).config.system.build.toplevel;
          # The PKI and backup modules on their own, as a server would use
          # them: no impermanence, no desktop.
          testServer =
            (nixpkgs.lib.nixosSystem {
              inherit system;
              modules = [
                # both, as goliath's VMs import them
                self.nixosModules.localPki
                self.nixosModules.backup
                {
                  services.localPki.certs = [
                    {
                      cn = "ci.local.yawk.at";
                      group = "nginx";
                    }
                  ];
                  services.backup = [
                    {
                      directories = [ "/var/lib" ];
                      excludes = [ "*.log" ];
                    }
                  ];
                  services.smartd.enable = true;
                  networking.hostName = "ci";
                  fileSystems."/" = {
                    device = "/dev/vda";
                    fsType = "ext4";
                  };
                  boot.loader.grub.enable = false;
                  system.stateVersion = "26.05";
                }
              ];
            }).config.system.build.toplevel;
        in
        {
          home-activation = testHome.activationPackage;
          home-activation-work = testHomeWork.activationPackage;
          home-activation-idle = testHomeIdle.activationPackage;
          home-activation-claude = (mkTestHome { host.claude.enable = true; }).activationPackage;
          input-indicator = pkgs.callPackage ./pkgs/input-indicator.nix { };
          review-deploy = import ./pkgs/review-deploy/test.nix { inherit pkgs; };

          privacy =
            pkgs.runCommand "shared-config-privacy-check"
              {
                src = self;
                nativeBuildInputs = [ pkgs.ripgrep ];
              }
              ''
                cp -R "$src" source
                chmod -R u+w source

                # Base64 keeps the forbidden values themselves out of this public
                # source tree, so this check cannot accidentally match its own list.
                printf '%s' \
                  'b3JhY2xlCmhlY2F0ZQpjaXNjbwp2YmFuCmpvbmFzLmtvbnJhZEBvcmFjbGUuY29tCi9vcHQvY2lzY28K' \
                  | base64 --decode > forbidden-markers

                while IFS= read -r marker; do
                  if rg --hidden --ignore-case --fixed-strings -- "$marker" source; then
                    echo "Public source contains a private marker" >&2
                    exit 1
                  fi
                done < forbidden-markers

                touch "$out"
              '';
        }
        // nixpkgs.lib.optionalAttrs (system == "x86_64-linux") {
          admin-auth = import ./nixos/admin/test.nix { inherit pkgs; };
          nixos-eval = testSystem;
          nixos-eval-server = testServer;
        }
      );

      formatter = forAllSystems (system: nixpkgs.legacyPackages.${system}.nixfmt-tree);
    };
}
