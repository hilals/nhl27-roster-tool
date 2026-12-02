"""Tool to adjust team 22 (Arizona/Utah) name branding in kOtt / StEO."""
import sys, os, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nhlsave, edb, verify_crc

S = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'user', 'home', '1000', 'savedata', 'CUSA37933') + os.sep

def set_team_branding(slot, mode='utah'):
    r = nhlsave.Roster(S + slot)
    tabs = edb.load_by_tag(r.db)
    T = tabs['kOtt']
    rec22 = T.rec0 + 22 * T.rs

    def put_str(off, bits, s):
        byte_off = rec22 + off // 8
        byte_len = (bits + 7) // 8
        encoded = s.encode('latin1')[:byte_len - 1]
        r.db[byte_off : byte_off + byte_len] = encoded.ljust(byte_len, b'\0')

    def put_bits(off, bits, val):
        cur = int.from_bytes(r.db[rec22 : rec22 + T.rs], 'little')
        mask = ((1 << bits) - 1) << off
        cur = (cur & ~mask) | ((val & ((1 << bits) - 1)) << off)
        r.db[rec22 : rec22 + T.rs] = cur.to_bytes(T.rs, 'little')

    if mode == 'revert_arizona':
        put_str(104, 240, 'Arizona')
        put_str(936, 200, '')
        put_str(1160, 96, 'PHX')
        put_str(2032, 256, 'Arizona Coyotes')
        put_str(2288, 96, 'ARZ')
        put_str(2672, 256, 'Arizona Coyotes')
        put_bits(3100, 15, 22) # bWwG = 22 (NhlTeamName_Arizona)
        put_bits(3165, 1, 1)   # kKYN = 1 (licensed)
        put_bits(3410, 1, 0)   # KYOi = 0
        # Revert StEO
        T_steo = tabs['StEO']
        rec22_s = T_steo.rec0 + 22 * T_steo.rs
        b_off = rec22_s + 120 // 8; b_len = 240 // 8
        r.db[b_off : b_off + b_len] = b'Tempe, AZ'.ljust(b_len, b'\0')
        b_off = rec22_s + 696 // 8; b_len = 360 // 8
        r.db[b_off : b_off + b_len] = b'Arizona Arena'.ljust(b_len, b'\0')
        print(f"[{slot}] Reverted row 22 to Arizona Coyotes (bWwG=22)")

    elif mode == 'utah':
        # bWwG must remain 22 to stay an active NHL franchise
        put_str(104, 240, 'Utah')
        put_str(936, 200, '')
        put_str(1160, 96, 'UTA')
        put_str(2032, 256, 'Utah Mammoth')
        put_str(2288, 96, 'UTA')
        put_str(2672, 256, 'Utah Mammoth')
        put_bits(3100, 15, 22)  # bWwG = 22
        put_bits(3165, 1, 1)   # kKYN = 1
        put_bits(3410, 1, 0)   # KYOi = 0
        print(f"[{slot}] Set Utah Mammoth with bWwG=22")

    elif mode == 'custom_flags':
        # Unlicensed/custom team flag to allow custom string display
        put_str(104, 240, 'Utah')
        put_str(936, 200, 'Mammoth')
        put_str(1160, 96, 'UTA')
        put_str(2032, 256, 'Utah Mammoth')
        put_str(2288, 96, 'UTA')
        put_str(2672, 256, 'Utah Mammoth')
        put_bits(3100, 15, 22)  # bWwG = 22
        put_bits(3165, 1, 0)   # kKYN = 0 (custom flag)
        put_bits(3410, 1, 1)   # KYOi = 1
        print(f"[{slot}] Set Utah Mammoth with custom flags (bWwG=22, kKYN=0, KYOi=1)")

    r.save()
    bad = verify_crc.check(bytes(r.db))
    print(f"Saved {slot}, bad CRCs: {bad}")

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'custom_flags'
    slot = sys.argv[2] if len(sys.argv) > 2 else 'RosterCustom6'
    set_team_branding(slot, mode)
