# Easy Debian

A lightweight Debian Stable live desktop for 64-bit PCs. It uses XFCE and includes Firefox ESR, Synaptic for installing and removing software, NetworkManager's desktop controls, and ClamAV with FreshClam for virus-definition updates. The image includes Debian's live installer launcher and a graphical antivirus app for scanning and handling detections.

The build follows Debian's live-build process and targets the current Debian Stable release. It is a repeatable build from the checked-in configuration; Debian package updates mean separate builds are not guaranteed to be byte-for-byte identical.

## Download the ISO

1. Push this project to GitHub with Actions enabled. The workflow builds an ISO on pushes to `main` and can also be started from the repository's **Actions** tab with **Build Easy Debian ISO** → **Run workflow**.
2. Each successful build on `main` publishes `easy-debian-amd64.iso` and `SHA256SUMS` as assets in a GitHub release. Download the latest build from the repository's **Releases** page; the ISO is also available at `https://github.com/orbit-cyber/easy-debian/releases/latest/download/easy-debian-amd64.iso`.
3. Use a USB image writer such as Rufus to write the ISO to a USB drive. Writing an image erases the USB drive, so copy off any files you need first.
4. Boot the PC from the USB drive to try the live desktop. To install, open the Debian installer from the desktop and follow its steps. Back up important files before installing or changing disk partitions.

FreshClam downloads and refreshes virus definitions when the system has an internet connection. Installed systems also check for and install updates from Debian Stable automatically each day when online, using unattended-upgrades. Automatic updates do not restart the computer. The ISO is for amd64 PCs; it is not an ARM image.

## Restore files from a backup

Easy Debian includes Déjà Dup (shown in the Applications menu as **Backups**) for creating and managing desktop backups. Open **Restore Files from Backup** to browse available backup dates and select files or folders. Déjà Dup can restore them to their original locations or to another folder, and asks before replacing files that already exist. Set up a backup location in **Backups** before restoring.

## Antivirus app

Open **Easy Debian Antivirus** from the applications menu. Choose **Update definitions** to ask FreshClam to check for updates, then scan a selected file or folder. Detected files appear in the results list; select them to move them into your private quarantine folder under `~/.local/share/easy-debian-antivirus/quarantine`, or permanently delete them. Updating definitions may ask you to authenticate through the desktop authorization dialog.

## Build locally on Debian

From the project directory, install the build dependencies and run live-build as root:

```sh
sudo apt-get update
sudo apt-get install -y live-build debootstrap squashfs-tools xorriso isolinux syslinux-common grub-pc-bin grub-efi-amd64-bin grub-efi-ia32-bin mtools dosfstools
sudo sh auto/config
sudo lb build
```

The ISO is produced in the build directory. GitHub Actions validates it, saves a short-lived workflow artifact, and publishes the ISO with a SHA-256 checksum as assets in the latest GitHub release.
