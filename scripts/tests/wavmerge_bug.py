# Script to test for wav_merge_files() buggy behavior
# 2026-12-01 Thomas Perl <m@thp.io>

# Input data contains bytes after the WAV data:
#  (A) If audio data ends up on a 4096-byte boundary, only a misleading error is printed (no trash)
#  (B) If audio data does not end up on a 4096-byte boundary, but audio data PLUS bytes after audio do end up on a
#      4096-byte boundary, a misleading error is printed and trash is written to the output file
#  (C) Otherwise, trash is written to the output file, silently
# Input data does not contain bytes after the WAV data:
#  (D) If audio data ends up on a 4096-byte boundary, only a misleading error is printed (same as (A))
#  (E) If audio data does not end up on a 4096-byte boundary, everything is fine (default case; not tested)
# (F) Case where the WAV file is truncated -- less audio data

# Usage (all from a Git checkout's root folder):
#     meson build
#     ninja -C build
#     python3 scripts/tests/wavmerge_bug.py

import wave
import os
import tempfile
import subprocess
import sys

def cmd(*args):
    print(args)
    res = subprocess.call(args)
    if res != 0:
        print(f"ERROR: {args} exited with status {res}")
        return 1
    return 0


# Size of a 16-bit stereo WAV file given number of frames and repetitions
def wav_file_n_bytes(frames, repeat):
    return 44 + 2 * 2 * frames * repeat


errors = 0
with tempfile.NamedTemporaryFile(suffix=".wav") as trailing, \
        tempfile.NamedTemporaryFile(suffix=".wav") as silent, \
        tempfile.NamedTemporaryFile(suffix=".wav") as retonly, \
        tempfile.NamedTemporaryFile(suffix=".wav") as truncated, \
        tempfile.NamedTemporaryFile(suffix=".wav") as output:

    print("== A ==")
    # (A) - trailing data, but audio ends on a 4096-byte boundary
    w = wave.open(retonly.name, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(44100)
    # exactly a 4096-byte block
    w.writeframes(b'xx'*2*(1024))
    w.close()
    with open(retonly.name, "ab") as fp:
        fp.write(b"y")

    os.unlink(output.name)
    errors += cmd("build/wavcli", "merge", "-o", output.name, retonly.name, retonly.name)
    data = open(output.name, "rb").read()
    expected = wav_file_n_bytes(1024, 2)
    if len(data) != expected:
        print(f"WAV size mismatch: {len(data)}, expected {expected}")
        errors += 1

    print("== B ==")
    # (B) - error message and trash (audio and trash end up on the boundary)

    # a WAV file with trash bytes within a 4096-byte block
    # that ends up returning the "ret" value to the caller
    w = wave.open(trailing.name, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(44100)
    # shorter than a 4096 byte block; fitting "TRAILING" below
    w.writeframes(b'xx'*2*(1023))
    w.close()
    # trailing bytes at the end of WAV data; these end up
    # exactly at the 4096-byte boundary; so that the loop
    # exits when the ret value is still non-zero.
    with open(trailing.name, "ab") as fp:
        fp.write(b"TRAILING")

    os.unlink(output.name)
    errors += cmd("build/wavcli", "merge", "-o", output.name, trailing.name, trailing.name)
    data = open(output.name, "rb").read()
    if b"TRAILING" in data:
        print("trash data appears in output file")
        errors += 1
    expected = wav_file_n_bytes(1023, 2)
    if len(data) != expected:
        print(f"WAV size mismatch: {len(data)}, expected {expected}")
        errors += 1

    print("== C ==")
    # (C) - audio and trash < 4096 bytes, trash silently; 4 bytes data; then 1 byte trash
    w = wave.open(silent.name, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(44100)
    w.writeframes(b'xx'*2*(1))
    w.close()
    # single byte trash
    with open(silent.name, "ab") as fp:
        fp.write(b"y")
    os.unlink(output.name)
    errors += cmd("build/wavcli", "merge", "-o", output.name, silent.name, silent.name, silent.name)
    data = open(output.name, "rb").read()
    expected = wav_file_n_bytes(1, 3)
    if data.endswith(b"y"):
        print("trash byte appears in output file")
        errors += 1
    if len(data) != expected:
        print(f"WAV size mismatch: {len(data)}, expected {expected}")
        errors += 1

    print("== F ==")
    # (F) - a truncated WAV file; this triggers a warning only and
    # will cause only the truncated audio to be copied
    w = wave.open(truncated.name, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(44100)
    w.writeframes(b'xx'*2*(1300))
    w.close()

    # truncated file; missing audio data
    os.truncate(truncated.name, wav_file_n_bytes(1200, 1))

    os.unlink(output.name)
    errors += cmd("build/wavcli", "merge", "-o", output.name, truncated.name, truncated.name, truncated.name)
    data = open(output.name, "rb").read()
    expected = wav_file_n_bytes(1200, 3)
    if len(data) != expected:
        print(f"WAV size mismatch: {len(data)}, expected {expected}")
        errors += 1

assert errors == 0, errors

print("Looks good")
