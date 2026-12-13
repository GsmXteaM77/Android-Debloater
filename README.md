<div align="center">

```
 █████╗ ███╗   ██╗██████╗ ██████╗  ██████╗ ██╗██████╗
██╔══██╗████╗  ██║██╔══██╗██╔══██╗██╔═══██╗██║██╔══██╗
███████║██╔██╗ ██║██║  ██║██████╔╝██║   ██║██║██║  ██║
██╔══██║██║╚██╗██║██║  ██║██╔══██╗██║   ██║██║██║  ██║
██║  ██║██║ ╚████║██████╔╝██║  ██║╚██████╔╝██║██████╔╝
╚═╝  ╚═╝╚═╝  ╚═══╝╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚═╝╚═════╝
██████╗ ███████╗██████╗ ██╗      ██████╗  █████╗ ████████╗███████╗██████╗
██╔══██╗██╔════╝██╔══██╗██║     ██╔═══██╗██╔══██╗╚══██╔══╝██╔════╝██╔══██╗
██║  ██║█████╗  ██████╔╝██║     ██║   ██║███████║   ██║   █████╗  ██████╔╝
██║  ██║██╔══╝  ██╔══██╗██║     ██║   ██║██╔══██║   ██║   ██╔══╝  ██╔══██╗
██████╔╝███████╗██████╔╝███████╗╚██████╔╝██║  ██║   ██║   ███████╗██║  ██║
╚═════╝ ╚══════╝╚═════╝ ╚══════╝ ╚═════╝ ╚═╝  ╚═╝   ╚═╝   ╚══════╝╚═╝  ╚═╝
```

# 👾 ANDROID DEBLOATER v1.7

**by GsmXteaM • Termux • Root + Shizuku**

[![Python](https://img.shields.io/badge/Python-3.x-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org)
[![Termux](https://img.shields.io/badge/Termux-Android-000000?style=for-the-badge&logo=android&logoColor=white)](https://github.com/termux/termux-app)
[![Shizuku](https://img.shields.io/badge/Shizuku-No_Root-00C853?style=for-the-badge)](https://github.com/RikkaApps/Shizuku)
[![Magisk](https://img.shields.io/badge/Root-Magisk_/_KernelSU_/_APatch-00B0FF?style=for-the-badge)](https://github.com/topjohnwu/Magisk)

*Matikan bloatware bawaan yang tidak pernah kamu pakai, dengan aman dan bisa dikembalikan.*

</div>

---

## 📖 Cara Membaca Daftar

| Daftar | Arti |
|---|---|
| 🟢 **SAFE** (917) | Aman dimatikan, fungsi inti HP tetap jalan |
| 🟡 **CAUTION** (1.083) | Bisa dimatikan, tapi ada fitur yang berhenti; baca dulu, ketik `DISABLE` untuk konfirmasi |
| 🔴 **BLOCKED** (311) | Tidak pernah disentuh, mematikannya bisa merusak HP |

Setiap aplikasi diberi label: `[uninstall + delete data]` untuk aplikasi non-sistem, `[disable only]` untuk aplikasi sistem, dan `[blocked]` untuk yang terkunci demi keamananmu.

## ✨ Fitur Utama

- **Root + Shizuku dalam satu script** — deteksi backend otomatis: root dicoba dulu lewat `su`, kalau tidak ada root otomatis pakai Shizuku. Bisa dipaksa dengan flag `--root`, `--shizuku`, atau `--auto`
- **2.311 aplikasi** dengan nama asli, multi-brand dan region ROM (Xiaomi, Samsung, OPPO, Vivo, Realme, Pixel, ASUS, Sony, LG, dan banyak lagi, termasuk carrier)
- **Deteksi brand, ROM, dan region otomatis** — hanya aplikasi brand kamu yang ditampilkan, brand tak dikenal fail-closed
- **Checklist mulai kosong** — Enter tidak sengaja tidak mematikan apa pun
- **Restore lengkap** — selective restore, restore per sesi, restore point otomatis, undo sesi terakhir
- **Preset** Light, Balanced, Aggressive, Privacy, Gaming
- **Menu X Hapus Permanen (khusus Root)** — hapus file APK sistem daftar SAFE/CAUTION, dibackup dulu ke `/sdcard/Debloater/permanent-backup/`, plus **Pasang Ulang dari Backup** sebagai aplikasi biasa atau aplikasi sistem
- ✅ **Menu X teruji di perangkat nyata** — Samsung SM-X115 (Galaxy Tab A9, Android 16 One UI 8, partisi EROFS, root sementara DirtyFrag + KernelSU): hapus permanen satu paket, backup terverifikasi, overlay modul KernelSU, pasang ulang aplikasi sistem, dan boot normal semuanya lulus
- **Menu R Reboot 5 mode** — Soft Reboot, Reboot Perangkat, Recovery, Fastboot, Bootloader (Samsung otomatis jadi Download Mode untuk Odin)
- **5 bahasa** — Indonesia, English, 한국어, 日本語, 中文, semua menu mengikuti bahasa yang dipilih
- **75 tema**, 20 gaya maskot (kucing, burung hantu, penguin Linux, hacker, terminal, dan lainnya), animasi, result card, health check, permission audit
- **Menu Changelog** di Tools dengan opsi bahasa Indonesia dan Inggris, bisa dibaca langsung di dalam script tanpa internet
- Navigasi menu rapi: selesai menjalankan fitur kembali ke menu fitur itu, 0/q naik satu tingkat

## 🚀 Cara Install & Jalankan

Di Termux:

```bash
pkg install python git
git clone https://github.com/GsmXteaM77/Android-Debloater
cd Android-Debloater
python Android-Debloater.py
```

Script `Android-Debloater.py` dirilis dalam versi obfuscated (isi dikaburkan).

- **Non-root:** pasang dan jalankan [Shizuku](https://github.com/RikkaApps/Shizuku) dulu, script akan memandu setup-nya otomatis.
- **Root:** saat pertama jalan akan muncul popup izin Magisk/KernelSU/APatch untuk Termux, tap **Grant/Allow**. Popup hanya muncul sekali per run.

## 🛡️ Keamanan

- Non-root: tanpa root, tanpa menghapus file sistem, aplikasi sistem hanya dimatikan secara reversible lewat Shizuku
- Root Mode bersifat opsional; penghapusan permanen hanya ada di menu X, dengan backup APK dulu dan konfirmasi ketik `HAPUS PERMANEN`
- Aplikasi BLOCKED tidak bisa dimatikan, di-uninstall, atau dihapus permanen; aplikasi tak dikenal tidak pernah disentuh
- Proteksi aplikasi default dan aplikasi terakhir (launcher, keyboard, dialer, SMS, browser, dan lainnya)
- Aplikasi financing/device-lock hanya untuk HP yang sudah lunas dan dilepas provider

## 📚 Changelog

Riwayat lengkap dari v1.0 sampai v1.7 ada di [CHANGELOG_ID.txt](CHANGELOG_ID.txt) (Bahasa Indonesia) dan [CHANGELOG.txt](CHANGELOG.txt) (English).

---

<div align="center">

*Bongkar untuk memahami, bukan untuk merusak. Be ethical hacking, not a criminal.*

**☆ GsmXteaM ☆**

</div>
