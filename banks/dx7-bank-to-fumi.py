#!/usr/bin/env python3
import sys
from pathlib import Path

BANK_HEADER_LEN = 6
PATCH_SIZE = 128
NUM_PATCHES = 32
EXPECTED_BANK_LEN = BANK_HEADER_LEN + (PATCH_SIZE * NUM_PATCHES) + 2  # 4104 octets


def dx7_bank_to_c_arrays(bank_path: Path) -> str:
    data = bank_path.read_bytes()

    if len(data) < EXPECTED_BANK_LEN:
        raise ValueError(
            f"Fichier trop court ({len(data)} octets) pour une banque DX7 de 32 voix "
            f"({EXPECTED_BANK_LEN} octets attendus)."
        )

    if data[0] != 0xF0 or data[1] != 0x43:
        raise ValueError("En-tête SysEx invalide : ce n'est pas un message Yamaha (0xF0 0x43).")

    blocks = []

    for patch_idx in range(NUM_PATCHES):
        start = BANK_HEADER_LEN + (patch_idx * PATCH_SIZE)
        end = start + PATCH_SIZE
        params_128 = [b & 0x7F for b in data[start:end]]

        # Le nom du patch occupe 10 caractères aux index 118..127 de chaque bloc de 128 octets
        raw_name = "".join(chr(b) if 32 <= b < 127 else " " for b in params_128[118:128])
        patch_name = raw_name.strip().replace("*/", "* /") or f"Patch_{patch_idx + 1:02d}"

        lines = []
        for i in range(0, PATCH_SIZE, 16):
            chunk = ", ".join(f"{val:3d}" for val in params_128[i : i + 16])
            lines.append(f"         {chunk},")

        body = "\n".join(lines)
        blocks.append(f"{{ /* {patch_name} */\n{body}\n    }},")

    return "\n".join(blocks)


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python dx7_bank_to_c.py <banque.syx>")
        sys.exit(1)

    bank_path = Path(sys.argv[1])
    print(dx7_bank_to_c_arrays(bank_path))


if __name__ == "__main__":
    main()