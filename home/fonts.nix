# Everything in the Nix store has the same mtime, so fontconfig cannot tell
# that the profile's font directories changed and keeps using its old cache:
# newly installed fonts stay invisible to apps that find fonts through the
# profile path. Drop the cache entries for that path on every switch.
{ config, lib, ... }:
{
  home.activation.dropProfileFontCache = lib.hm.dag.entryAfter [ "installPackages" ] ''
    fontCacheDir=${lib.escapeShellArg "${config.xdg.cacheHome}/fontconfig"}
    if [[ -d "$fontCacheDir" ]]; then
      # Match on the directory recorded inside the cache file. The file names
      # are hashes that differ between fontconfig versions.
      { grep -rlaF --null -- ${lib.escapeShellArg "${config.home.profileDirectory}/share/fonts"} "$fontCacheDir" || true; } \
        | while IFS= read -r -d "" fontCache; do
          run rm -f $VERBOSE_ARG -- "$fontCache"
        done
    fi
  '';
}
