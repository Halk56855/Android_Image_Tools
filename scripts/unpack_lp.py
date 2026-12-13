import os
import struct
import sys


def unpack_super(src: str, out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    lp_geometry_magic = 0x616C4467
    lp_header_magic = 0x414C5030

    with open(src, "rb") as f:
        f.seek(0x1000)
        geom_data = f.read(52)
        if len(geom_data) < 20:
            return
        g_magic, _ = struct.unpack("<II", geom_data[:8])
        if g_magic != lp_geometry_magic:
            print("Not a standard LP geometry header at 0x1000:", hex(g_magic))
            return

        meta_offset = 0x3000
        f.seek(meta_offset)
        hdr_data = f.read(160)
        if len(hdr_data) < 92:
            return
        h_magic, _, _, h_size = struct.unpack("<IHHI", hdr_data[:12])
        if h_magic != lp_header_magic:
            print("Unexpected LP metadata header magic:", hex(h_magic))
            return

        part_off, part_cnt, part_sz = struct.unpack("<III", hdr_data[16:28])
        ext_off, ext_cnt, ext_sz = struct.unpack("<III", hdr_data[28:40])
        names_off, names_cnt, names_sz = struct.unpack("<III", hdr_data[80:92])

        names_bytes = b""
        if 0 < names_cnt < 512 and 0 < names_sz < 4096:
            f.seek(meta_offset + h_size + names_off)
            names_bytes = f.read(names_cnt * names_sz)

        def get_name(idx: int, fallback_idx: int) -> str:
            if idx >= 0 and names_sz > 0 and (idx + 1) * names_sz <= len(names_bytes):
                raw_n = names_bytes[idx * names_sz : (idx + 1) * names_sz].split(b"\x00", 1)[0]
                decoded = raw_n.decode("utf-8", errors="ignore").strip()
                if decoded and all(32 <= ord(c) < 127 for c in decoded):
                    return decoded
            return f"lp_part_{fallback_idx}"

        extents = []
        if 0 < ext_cnt < 10000 and ext_sz >= 24:
            f.seek(meta_offset + h_size + ext_off)
            for _ in range(ext_cnt):
                eb = f.read(ext_sz)
                if len(eb) < 24:
                    break
                num_sectors, target_type, target_data, _ = struct.unpack("<QIIQ", eb[:24])
                extents.append((num_sectors, target_type, target_data))

        if 0 < part_cnt < 256 and part_sz >= 20:
            f.seek(meta_offset + h_size + part_off)
            for i in range(part_cnt):
                pb = f.read(part_sz)
                if len(pb) < 20:
                    break
                name_idx, _, first_ext, num_ext, _ = struct.unpack("<iIIiI", pb[:20])
                if num_ext <= 0:
                    continue
                pname = get_name(name_idx, i)
                out_path = os.path.join(out_dir, f"{pname}.img")
                with open(out_path, "wb") as out_f:
                    for e_idx in range(first_ext, min(first_ext + num_ext, len(extents))):
                        n_sec, t_type, t_data = extents[e_idx]
                        byte_len = n_sec * 512
                        if t_type == 0:
                            f.seek(t_data * 512)
                            rem = byte_len
                            while rem > 0:
                                chunk = f.read(min(rem, 4 * 1024 * 1024))
                                if not chunk:
                                    break
                                out_f.write(chunk)
                                rem -= len(chunk)
                        elif t_type == 1:
                            out_f.seek(byte_len, os.SEEK_CUR)
                            out_f.truncate(out_f.tell())
                print("Extracted LP partition:", out_path)


if __name__ == "__main__":
    if len(sys.argv) >= 3:
        unpack_super(sys.argv[1], sys.argv[2])
