#include <windows.h>
#include <d3dkmthk.h>

#include <charconv>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string_view>

static bool parse_hex(std::string_view field, std::uint32_t & value) {
    const auto result = std::from_chars(field.data(), field.data() + field.size(), value, 16);
    return result.ec == std::errc{} && result.ptr == field.data() + field.size();
}

int main(int argc, char ** argv) {
    if (argc != 2) {
        std::fprintf(stderr, "Usage: wddm-adapter-address luid_0xHHHHHHHH_0xLLLLLLLL\n");
        return 2;
    }
    const std::string_view text(argv[1]);
    std::uint32_t high = 0;
    std::uint32_t low = 0;
    if (text.size() != 26 || text.substr(0, 7) != "luid_0x" || text.substr(15, 3) != "_0x"
            || !parse_hex(text.substr(7, 8), high) || !parse_hex(text.substr(18, 8), low)) {
        std::fprintf(stderr, "Invalid LUID\n");
        return 2;
    }

    D3DKMT_OPENADAPTERFROMLUID open{};
    static_assert(sizeof(high) == sizeof(open.AdapterLuid.HighPart));
    std::memcpy(&open.AdapterLuid.HighPart, &high, sizeof(high));
    open.AdapterLuid.LowPart = low;
    const auto open_status = D3DKMTOpenAdapterFromLuid(&open);
    if (open_status != 0) {
        std::fprintf(stderr, "D3DKMTOpenAdapterFromLuid: 0x%08lx\n", static_cast<unsigned long>(open_status));
        return 3;
    }

    D3DKMT_ADAPTERADDRESS address{};
    D3DKMT_QUERYADAPTERINFO query{};
    query.hAdapter = open.hAdapter;
    query.Type = KMTQAITYPE_ADAPTERADDRESS;
    query.pPrivateDriverData = &address;
    query.PrivateDriverDataSize = sizeof(address);
    const auto query_status = D3DKMTQueryAdapterInfo(&query);
    D3DKMT_CLOSEADAPTER close{};
    close.hAdapter = open.hAdapter;
    const auto close_status = D3DKMTCloseAdapter(&close);
    if (query_status != 0 || close_status != 0) {
        std::fprintf(stderr, "Query status: 0x%08lx, close status: 0x%08lx\n",
                     static_cast<unsigned long>(query_status), static_cast<unsigned long>(close_status));
        return 3;
    }
    if (address.BusNumber > 255 || address.DeviceNumber > 31 || address.FunctionNumber > 7) {
        std::fprintf(stderr, "Invalid PCI address\n");
        return 3;
    }
    std::printf("{\"luid\":\"%s\",\"bus\":%u,\"device\":%u,\"function\":%u}\n", argv[1],
                address.BusNumber, address.DeviceNumber, address.FunctionNumber);
    return 0;
}
