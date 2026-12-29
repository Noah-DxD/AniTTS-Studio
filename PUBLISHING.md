# Studio 0.3.0 beta release

The public client reads the engine catalog from `main/assets/engines-v3.json` and uses the release tag `v0.3.0` for Studio and Irodori parts. The catalog embedded in Setup supports a first install without a separate update check. The legacy catalog is for 0.2.0 clients.

## Prepare

- Build with the procedure in README.md from a clean staging directory. Review NOTICE and THIRD_PARTY_NOTICES.md when dependencies change. Keep the Qt and PySide source archive links, license texts, library replacement instructions and build files available to recipients.
- Check every branch, tag, release and asset that would become visible. Keep private builds and offline kits out of the public distribution. A previously published preview should be withdrawn or moved to private storage before switching repository visibility. Its download URLs will stop working. Keep a backup for existing users.
- Run the fast unit suite and one install using the release parts. For a local test before publication, populate a temporary cache by SHA-256 from the release files and verified upstream packages. Keep personal samples out of the test.
- Run `python release_checksums.py` after packaging. This verifies sizes and digests against the manifests and creates SHA256SUMS.txt.
- Prepare a draft prerelease with the exact source commit. Attach the installer, matching numbered Studio and Irodori parts, and SHA256SUMS.txt. Do not upload the offline ZIP files, model weights, user profiles, generated packs or the contents of the build folder. Verify GitHub asset digests against the local manifest.

## Publish after approval

1. Merge the reviewed source into main. Verify the raw catalog path and that the release target is the reviewed commit.
2. Check for superseded private release assets, then make the repository public and publish the v0.3.0 prerelease. Keep the direct installer URL in README.md. The prerelease may not appear as GitHub’s latest stable release.
3. Without GitHub credentials, fetch the raw catalog, installer and a short range from one Studio part and one Irodori part. Confirm the installer checksum. The private draft cannot serve these requests anonymously.
4. If the release must be withdrawn, remove its download links and preserve installed users’ project data. Never replace a released artifact with different bytes under the same name.
