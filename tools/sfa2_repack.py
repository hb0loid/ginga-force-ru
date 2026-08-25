"""Rebuild a SnowFoxArcFine archive, optionally replacing named entries."""
import argparse
import hashlib
import os
import sys
from pathlib import Path

from Crypto.Cipher import AES
from Crypto.Util import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sfa2 import Entry, build_index, crypt_index, entry_crc, open_archive
from sfa2_extract import entry_bytes
from sfa_utils import gzip_pack

FILE_ITERS = 127
FILE_HEADER_SIZE = 96


def parse_replacement(value):
    if '=' not in value:
        raise argparse.ArgumentTypeError('replacement must be ENTRY=PATH')
    name, path = value.split('=', 1)
    name = name.replace('/', '\\')
    if not name:
        raise argparse.ArgumentTypeError('entry name cannot be empty')
    return name, Path(path)


def encrypt_blob(header, plaintext):
    if len(header) != FILE_HEADER_SIZE:
        raise ValueError('encrypted entry has an incomplete 96-byte header')
    key = hashlib.sha256(header[:64]).digest()
    for _ in range(FILE_ITERS):
        key = hashlib.sha256(key).digest()
    ctr = Counter.new(128, initial_value=int.from_bytes(header[64:80], 'big'))
    ciphertext = AES.new(key, AES.MODE_CTR, counter=ctr).encrypt(plaintext)
    return header + ciphertext


def clone_entry(source):
    result = Entry()
    result.name = source.name
    result.name_raw = source.name_raw
    result.f0 = source.f0
    result.f1 = source.f1
    result.f2 = source.f2
    result.f3 = source.f3
    result.f4 = source.f4
    return result


def rebuild(source_path, output_path, replacements, verify_all=False):
    if source_path.resolve() == output_path.resolve():
        raise ValueError('output must not overwrite the source archive')

    archive = open_archive(source_path)
    source_entries = archive['entries']
    source_names = {e.name: e for e in source_entries}

    bad_input_crc = [e.name for e in source_entries if entry_crc(
        e.name_raw, e.f0, e.f1, e.f2, e.f3) != e.f4]
    if bad_input_crc:
        raise ValueError('source index contains invalid CRC: %s' % bad_input_crc[0])

    unknown = sorted(set(replacements) - set(source_names))
    if unknown:
        raise ValueError('entry does not exist: %s' % unknown[0])

    replacement_data = {}
    for name, path in replacements.items():
        if not path.is_file():
            raise ValueError('replacement file does not exist: %s' % path)
        replacement_data[name] = path.read_bytes()

    payload = bytearray()
    output_entries = []
    for source in source_entries:
        start = archive['payload_off'] + source.f0
        original_blob = archive['data'][start:start + source.f1]
        result = clone_entry(source)
        result.f0 = len(payload)

        if source.name in replacement_data:
            raw = replacement_data[source.name]
            packed = gzip_pack(raw) if source.f2 & 0x001 else raw
            if source.f2 & 0x100:
                blob = encrypt_blob(original_blob[:FILE_HEADER_SIZE], packed)
            else:
                blob = packed
            result.f1 = len(blob)
            result.f3 = len(raw)
            print('%s: %d -> %d raw bytes, %d -> %d stored bytes' % (
                source.name, source.f3, result.f3, source.f1, result.f1))
        else:
            blob = original_blob

        result.f4 = entry_crc(
            result.name_raw, result.f0, result.f1, result.f2, result.f3)
        payload += blob
        output_entries.append(result)

    index = build_index(output_entries)
    if len(index) != archive['n']:
        raise ValueError('rebuilt index size changed: %d != %d' %
                         (len(index), archive['n']))
    encrypted_index = crypt_index(index, archive['key'], archive['iv'])
    output = archive['data'][:82] + encrypted_index + payload

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(output)

    check = open_archive(output_path)
    for e in check['entries']:
        actual_crc = entry_crc(e.name_raw, e.f0, e.f1, e.f2, e.f3)
        if actual_crc != e.f4:
            raise ValueError('output index CRC failed for %s' % e.name)

    check_by_name = {e.name: e for e in check['entries']}
    for name, expected in replacement_data.items():
        actual = entry_bytes(check, check_by_name[name])
        if actual != expected:
            raise ValueError('replacement verification failed for %s' % name)

    if verify_all:
        for source, result in zip(source_entries, check['entries']):
            expected = replacement_data.get(source.name)
            if expected is None:
                expected = entry_bytes(archive, source)
            if entry_bytes(check, result) != expected:
                raise ValueError('full verification failed for %s' % source.name)

    identical = output == archive['data']
    print('wrote %s (%d entries, %d bytes, byte-identical=%s)' %
          (output_path, len(output_entries), len(output), identical))
    return identical


def main():
    parser = argparse.ArgumentParser(
        description='Rebuild an SFA archive and replace entries by archive name.')
    parser.add_argument('archive', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--replace', action='append', default=[],
                        type=parse_replacement, metavar='ENTRY=PATH')
    parser.add_argument('--verify-all', action='store_true',
                        help='extract and compare every output entry')
    args = parser.parse_args()

    replacements = dict(args.replace)
    if len(replacements) != len(args.replace):
        raise SystemExit('the same entry was specified more than once')
    try:
        rebuild(args.archive, args.output, replacements, args.verify_all)
    except (AssertionError, OSError, ValueError) as exc:
        raise SystemExit('error: %s' % exc)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
