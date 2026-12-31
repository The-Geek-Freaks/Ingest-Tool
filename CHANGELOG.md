# Changelog

All notable changes to the Ingest-Tool are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [0.3.1] - 2026-12-31

### Fixed
- **Nothing was copied when the target folder was the source folder itself or one of its parents** (for example ingesting `D:/Import` into `D:/`): every file counted as "already in its target folder" and the run ended with "no files match the rules". Only copies inside an archive that lies within the source are left out now.

## [0.3.0] - 2026-12-31

A new program under the old name. The copy engine, the drive detection and the window were written from scratch, around one promise: a file that is reported as copied exists completely at the destination, with the same content as the source, and no file that was already there has been changed.

### Added
- **Windows, Linux and macOS.** Drives are detected through the operating system; `pywin32` is no longer needed. The only dependency is PySide6 (Qt 6).
- **Verified copies**: every file is written to a temporary `.part` file, read back, compared by checksum (BLAKE2b) and only then given its final name. A cancelled or failed copy leaves nothing behind.
- **Nothing is overwritten**: a file that already exists with the same content is skipped; a different file with the same name is saved next to it as `name_1.ext`.
- **Rules with tokens**: `{date}`, `{year}`, `{month}`, `{day}` (from the file's date), `{ext}` and `{label}` (name of the drive) in the target folder; `*` as a rule for everything else; optional "keep the folder structure".
- **Automatic start** when a removable drive is connected (off by default); drives you untick are remembered.
- **Delete the source after a verified copy** (off by default, asks first, only possible with verification).
- **Command line**: `ingest-tool copy <source> --rule ".mp4,.mov=D:/Footage/{date}"`, `ingest-tool drives`.
- Presets for rule sets, German and English interface, dark and light theme, drag and drop of files and folders.
- File dates are kept. Free space is checked before each file. If a card is pulled, the run stops with a clear message.
- Settings live in the configuration folder of the user and are written atomically. The `settings.json` of version 0.2 (mappings and excluded drives) is imported on first start.
- Tests for every one of these promises, run on Windows, Linux and macOS for every push; release builds for the three systems.

### Fixed
Problems of version 0.2.0, found by reading its code:
- An existing target file of a different size was overwritten without notice, and a file of the same size was skipped without comparing the content.
- Files were written directly under their final name; an aborted copy left a partial file that looked complete.
- The "verify" setting (MD5/SHA1) was never used; after copying only the size was compared.
- Start button, automatic start and the drive watcher depended on attributes that were never set, so in practice only drag and drop copied anything.
- "Delete source", pause and cancel had no effect on a running copy.
- The program installed development tools with `pip` at every start and failed to start without the undeclared package `xxhash`.
- Settings were read from the current folder, and the repository shipped a personal `settings.json`.

### Removed
- About 20,000 lines of unused or duplicated modules (three settings managers, two copy engines, network and metadata code that was never called).
- Features that the old README listed but the program never had (cloud storage, encryption, format conversion, EXIF sorting, batch renaming, scheduling). They are no longer advertised.

## [0.2.0] - 2025-01-18

- Feature upgrade and plugin manager (Windows only).
