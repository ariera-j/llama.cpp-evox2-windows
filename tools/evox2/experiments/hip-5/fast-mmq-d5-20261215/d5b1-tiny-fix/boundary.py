from fractions import Fraction
import struct
def fp(i):
    return struct.unpack('>f', i.to_bytes(4,'big'))[0]
mid = 2**128 - 2**103
limit = Fraction(127, mid)
i = int.from_bytes(struct.pack('>f', float(limit)), 'big')
if fp(i) > limit:
    i -= 1
assert fp(i) <= limit < fp(i+1)
assert i == 0x02fe0000
for j in (i-1,i,i+1):
    print(hex(j),fp(j),fp(j)/fp(0x800000), 'overflow', Fraction(fp(j))*mid <= 127)
