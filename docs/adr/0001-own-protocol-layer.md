# ADR 0001: Write a small protocol layer instead of wrapping a library

Status: Accepted

Date: 2026-12-17

## Relationships

- Extends: none
- Supersedes: none
- Related: none

## Context

The tool must stop and show raw bytes when a reply is malformed, decode the
config correctly, and always release keys. We looked for a library to reuse.

| Candidate | Finding |
|---|---|
| `ch9329` (PyPI) | Not available: PyPI returns 404 |
| `pych9329` 0.1.8 | Its successor. Right frames, but see the problems below |
| `kvm-serial` 1.5.8 | Never reads replies, has no `info` or config, and installs PyQt5, pynput, pyusb and more. Its US layout sends the wrong keys for `\`, `\|` and `~` |
| `ch9329Comm` 1.0.9 | Source only, last released in 2023. Not evaluated further |

Problems in `pych9329` 0.1.8, each reproduced by running it:

1. Replies are accepted with a wrong header and a wrong checksum.
2. USB state always reads "connected", because the byte is compared with the
   text `b"0x00"`.
3. The config's auto-Enter flag is read as 2 bytes instead of 1, so most of the
   fields after it are wrong.
4. An unknown key raises `NameError` instead of its own exception.

It also leaves keys held down if an error happens between press and release.

## Decision

Depend on `pyserial` only, and write the framing, decoding and key map here. The
part a library would have saved is small, and the part that matters most here
(strict replies, guaranteed release) is what the libraries lack.

`pych9329` was still useful as a cross-check: 183 keyboard and mouse frames came
out byte-for-byte identical, and all 97 US-layout characters agree.

## Consequences

- One runtime dependency: `pyserial` 3.5 (BSD). It is mature but has had no
  release since 2020. It is used only to open, read and write the port.
- We maintain the key map. Only the US layout is supported.
- The `pych9329` problems could be reported upstream.
