"""R2 application allowlist, strict two-channel delta replay, and bounded known-WER repost classification."""
from datetime import datetime, timezone
import re
import xml.etree.ElementTree as ET

CHANNELS = ("System", "Application")
COUNTS = ("safety_hold", "perf_disturbance", "allowed_info", "known_wer_repost")
WU = "Microsoft-Windows-WindowsUpdateClient"
WER_PROVIDER = "Windows Error Reporting"
WER_EVENT_ID = 1001
EVENT_NS = "http://schemas.microsoft.com/win/2004/08/events/event"
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
WER_STORE_PREFIXES = (
    "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\",
    "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportArchive\\",
)

# Fixed pre-boot WER reports from R10B-R3B evidence/r3b/wer-preboot-match.tsv (Application 47400-47438).
KNOWN_WER_REPOSTS = (
    {
        "prior_record": 47400,
        "prior_utc": "2026-12-07T12:40:49.8774375Z",
        "prior_utc_ms": 1796647249877,
        "event_type": "LiveKernelEvent",
        "p1": "1cc",
        "report_id": "b1a3e003-ca7e-402c-b943-bd974a9db701",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_1cc_e6db657458d93f2be1517cd37959f9dc593e640_00000000_b1a3e003-ca7e-402c-b943-bd974a9db701",
    },
    {
        "prior_record": 47401,
        "prior_utc": "2026-12-07T12:40:49.8957048Z",
        "prior_utc_ms": 1796647249895,
        "event_type": "AppTermFailureEvent",
        "p1": "",
        "report_id": "6261dfe5-2eff-488d-9c53-fd1358f38323",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_0_0_00000000_bd7c471f-c7c6-49cd-be9f-826dd48ee74f",
    },
    {
        "prior_record": 47402,
        "prior_utc": "2026-12-07T12:40:49.9120355Z",
        "prior_utc_ms": 1796647249912,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "c8cc04d1-a297-4a34-8bde-5c078d8d6aab",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_5055aa11ef261a3ea3838a09218e623fbbc3a_00000000_c8cc04d1-a297-4a34-8bde-5c078d8d6aab",
    },
    {
        "prior_record": 47403,
        "prior_utc": "2026-12-07T12:40:49.9291532Z",
        "prior_utc_ms": 1796647249929,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "4ec11b75-3619-4060-a5ef-abc8da317fe5",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_d86fa2f80b36030ce8e33c59f945df57f91686_00000000_4ec11b75-3619-4060-a5ef-abc8da317fe5",
    },
    {
        "prior_record": 47404,
        "prior_utc": "2026-12-07T12:40:49.9461108Z",
        "prior_utc_ms": 1796647249946,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "e340d03b-3e30-4f4f-adb2-0a3caefd15d4",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_996a4127fb4c608eeadd12c1b6059133d29dddb_00000000_e340d03b-3e30-4f4f-adb2-0a3caefd15d4",
    },
    {
        "prior_record": 47405,
        "prior_utc": "2026-12-07T12:40:49.9630406Z",
        "prior_utc_ms": 1796647249963,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "89e06562-f265-48ec-9a28-d99ae9b9b0d3",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_84f3291f7bb8b0cf42e3215b523da1f937f16_00000000_89e06562-f265-48ec-9a28-d99ae9b9b0d3",
    },
    {
        "prior_record": 47406,
        "prior_utc": "2026-12-07T12:40:49.9798995Z",
        "prior_utc_ms": 1796647249979,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "4fd1bf62-86d5-439a-960f-9a59eab9e014",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_84f3291f7bb8b0cf42e3215b523da1f937f16_00000000_4fd1bf62-86d5-439a-960f-9a59eab9e014",
    },
    {
        "prior_record": 47407,
        "prior_utc": "2026-12-07T12:40:49.9970011Z",
        "prior_utc_ms": 1796647249997,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "3cf754b8-2078-4de4-852c-ff4c7dbd52d8",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_84f3291f7bb8b0cf42e3215b523da1f937f16_00000000_3cf754b8-2078-4de4-852c-ff4c7dbd52d8",
    },
    {
        "prior_record": 47408,
        "prior_utc": "2026-12-07T12:40:50.0138925Z",
        "prior_utc_ms": 1796647250013,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "308cd4d9-3274-4e1b-aef8-ff9617e2939e",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_84f3291f7bb8b0cf42e3215b523da1f937f16_00000000_308cd4d9-3274-4e1b-aef8-ff9617e2939e",
    },
    {
        "prior_record": 47409,
        "prior_utc": "2026-12-07T12:40:50.0309805Z",
        "prior_utc_ms": 1796647250030,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "87910bec-a488-4c5c-a071-b71446b5ea75",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_84f3291f7bb8b0cf42e3215b523da1f937f16_00000000_87910bec-a488-4c5c-a071-b71446b5ea75",
    },
    {
        "prior_record": 47410,
        "prior_utc": "2026-12-07T12:40:50.0479235Z",
        "prior_utc_ms": 1796647250047,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "adcf85cd-aba0-4389-8df9-c8f3e96465e1",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_84f3291f7bb8b0cf42e3215b523da1f937f16_00000000_adcf85cd-aba0-4389-8df9-c8f3e96465e1",
    },
    {
        "prior_record": 47411,
        "prior_utc": "2026-12-07T12:40:50.0648615Z",
        "prior_utc_ms": 1796647250064,
        "event_type": "BlueScreen",
        "p1": "133",
        "report_id": "9a486a51-d7b3-422d-85e8-727b5b7e6ccf",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_133_8e30d5fd8fc58c8784f77bc1533f60e9a82e702_00000000_7754ecbb-171b-4035-b54a-b05db47dd1bb",
    },
    {
        "prior_record": 47412,
        "prior_utc": "2026-12-07T12:40:50.0801720Z",
        "prior_utc_ms": 1796647250080,
        "event_type": "BlueScreen",
        "p1": "133",
        "report_id": "403b6391-4f7d-47a4-b4fa-f20f14702c1e",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_133_b5ff01bed9294dcc2e6a762d63591337c8c5c4_00000000_1b3d72e4-8557-4493-8479-942aa41989b5",
    },
    {
        "prior_record": 47413,
        "prior_utc": "2026-12-07T12:40:50.0967235Z",
        "prior_utc_ms": 1796647250096,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "95a15e85-7b57-4a51-a018-8cbb9e1f56be",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_2b8076f7c68a44fc84ce62b9bf13d9c60632d68_00000000_95a15e85-7b57-4a51-a018-8cbb9e1f56be",
    },
    {
        "prior_record": 47414,
        "prior_utc": "2026-12-07T12:40:50.1132913Z",
        "prior_utc_ms": 1796647250113,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "5a026fe6-fe52-4386-909e-a0085750f6ce",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_2b8076f7c68a44fc84ce62b9bf13d9c60632d68_00000000_5a026fe6-fe52-4386-909e-a0085750f6ce",
    },
    {
        "prior_record": 47415,
        "prior_utc": "2026-12-07T12:40:50.1299241Z",
        "prior_utc_ms": 1796647250129,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "56f57c2a-8807-4d93-b74b-5a98a6a975db",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_2b8076f7c68a44fc84ce62b9bf13d9c60632d68_00000000_56f57c2a-8807-4d93-b74b-5a98a6a975db",
    },
    {
        "prior_record": 47416,
        "prior_utc": "2026-12-07T12:40:50.1469959Z",
        "prior_utc_ms": 1796647250146,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "f060e8c1-2f89-4c8e-9e1e-be4cc8eb01fd",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_2b8076f7c68a44fc84ce62b9bf13d9c60632d68_00000000_f060e8c1-2f89-4c8e-9e1e-be4cc8eb01fd",
    },
    {
        "prior_record": 47417,
        "prior_utc": "2026-12-07T12:40:50.1646480Z",
        "prior_utc_ms": 1796647250164,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "f838bba5-5b65-497d-ae09-ed86a42eca20",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_2b8076f7c68a44fc84ce62b9bf13d9c60632d68_00000000_f838bba5-5b65-497d-ae09-ed86a42eca20",
    },
    {
        "prior_record": 47418,
        "prior_utc": "2026-12-07T12:40:50.1818590Z",
        "prior_utc_ms": 1796647250181,
        "event_type": "BlueScreen",
        "p1": "19c",
        "report_id": "7a451805-d782-4175-bae9-099d808565f1",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_19c_b2912f40e9df7dadbf068ea5aee8185cde7ebb2_00000000_86716ddb-3627-4a78-99ed-346502efe6f5",
    },
    {
        "prior_record": 47419,
        "prior_utc": "2026-12-07T12:40:50.1989419Z",
        "prior_utc_ms": 1796647250198,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "85679fe3-efca-4b4d-8c1b-c7e5b6536ebc",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_85679fe3-efca-4b4d-8c1b-c7e5b6536ebc",
    },
    {
        "prior_record": 47420,
        "prior_utc": "2026-12-07T12:40:50.2159315Z",
        "prior_utc_ms": 1796647250215,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "f9775b2c-b222-465d-99b9-b8e6d3b54996",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_f9775b2c-b222-465d-99b9-b8e6d3b54996",
    },
    {
        "prior_record": 47421,
        "prior_utc": "2026-12-07T12:40:50.2329079Z",
        "prior_utc_ms": 1796647250232,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "6e7a8a36-c242-44b0-bec7-2bc6b07b9ccd",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_6e7a8a36-c242-44b0-bec7-2bc6b07b9ccd",
    },
    {
        "prior_record": 47422,
        "prior_utc": "2026-12-07T12:40:50.2499291Z",
        "prior_utc_ms": 1796647250249,
        "event_type": "BlueScreen",
        "p1": "d1",
        "report_id": "f7eb7ae1-8ad3-42e2-bac7-06e1cbdf3204",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_d1_8ba4fe193c7c5428c19dd25db3ec77e6da33e26_00000000_73bf355e-1eff-464c-a83e-e39aed7c3d12",
    },
    {
        "prior_record": 47423,
        "prior_utc": "2026-12-07T12:40:50.2669794Z",
        "prior_utc_ms": 1796647250266,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "a5f6a3bb-fe3a-4a7c-84c7-a70d3a453d16",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_a5f6a3bb-fe3a-4a7c-84c7-a70d3a453d16",
    },
    {
        "prior_record": 47424,
        "prior_utc": "2026-12-07T12:40:50.2839109Z",
        "prior_utc_ms": 1796647250283,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "e02aeabb-7842-47c2-9202-eee348faab02",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_e02aeabb-7842-47c2-9202-eee348faab02",
    },
    {
        "prior_record": 47425,
        "prior_utc": "2026-12-07T12:40:50.3009363Z",
        "prior_utc_ms": 1796647250300,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "d9da7987-858b-4af2-b880-06d087bd24e7",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_d9da7987-858b-4af2-b880-06d087bd24e7",
    },
    {
        "prior_record": 47426,
        "prior_utc": "2026-12-07T12:40:50.3178059Z",
        "prior_utc_ms": 1796647250317,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "457ce4f2-0e49-42e7-8c70-73d012e0afcc",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_457ce4f2-0e49-42e7-8c70-73d012e0afcc",
    },
    {
        "prior_record": 47427,
        "prior_utc": "2026-12-07T12:40:50.3349845Z",
        "prior_utc_ms": 1796647250334,
        "event_type": "LiveKernelEvent",
        "p1": "193",
        "report_id": "00e2db90-53da-4b5a-917e-d26d3f21aa77",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_193_481db55693277c43da6042207b9536ac63f58f74_00000000_00e2db90-53da-4b5a-917e-d26d3f21aa77",
    },
    {
        "prior_record": 47428,
        "prior_utc": "2026-12-07T12:40:50.3520066Z",
        "prior_utc_ms": 1796647250352,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "eea4118c-a773-44ea-8174-1048fde9733e",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_eea4118c-a773-44ea-8174-1048fde9733e",
    },
    {
        "prior_record": 47429,
        "prior_utc": "2026-12-07T12:40:50.3701678Z",
        "prior_utc_ms": 1796647250370,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "f66e8c47-ba27-48fb-a02f-fbf9626f3bd7",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_f66e8c47-ba27-48fb-a02f-fbf9626f3bd7",
    },
    {
        "prior_record": 47430,
        "prior_utc": "2026-12-07T12:40:50.3878937Z",
        "prior_utc_ms": 1796647250387,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "83818db1-e700-4300-ad0d-ebaa58e8fc43",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_83818db1-e700-4300-ad0d-ebaa58e8fc43",
    },
    {
        "prior_record": 47431,
        "prior_utc": "2026-12-07T12:40:50.4047463Z",
        "prior_utc_ms": 1796647250404,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "5b109866-c003-4c27-a230-155256fa1a6f",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_5b109866-c003-4c27-a230-155256fa1a6f",
    },
    {
        "prior_record": 47432,
        "prior_utc": "2026-12-07T12:40:50.4218953Z",
        "prior_utc_ms": 1796647250421,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "a239dfa4-fbd2-4f3d-9f51-c5ae2c146466",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_a239dfa4-fbd2-4f3d-9f51-c5ae2c146466",
    },
    {
        "prior_record": 47433,
        "prior_utc": "2026-12-07T12:40:50.4388654Z",
        "prior_utc_ms": 1796647250438,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "8f37bd09-a565-40b7-b5c0-8eca2df0917b",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_8f37bd09-a565-40b7-b5c0-8eca2df0917b",
    },
    {
        "prior_record": 47434,
        "prior_utc": "2026-12-07T12:40:50.4563276Z",
        "prior_utc_ms": 1796647250456,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "e2a46751-1e79-4ea7-ac3c-555a9e91fa79",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_e2a46751-1e79-4ea7-ac3c-555a9e91fa79",
    },
    {
        "prior_record": 47435,
        "prior_utc": "2026-12-07T12:40:50.4728791Z",
        "prior_utc_ms": 1796647250472,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "7dfd23e7-abc3-4a55-ba3c-a8a3dea90684",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_7dfd23e7-abc3-4a55-ba3c-a8a3dea90684",
    },
    {
        "prior_record": 47436,
        "prior_utc": "2026-12-07T12:40:50.4899818Z",
        "prior_utc_ms": 1796647250489,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "69fc1f55-5294-4c9e-9417-96df963a71bf",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_69fc1f55-5294-4c9e-9417-96df963a71bf",
    },
    {
        "prior_record": 47437,
        "prior_utc": "2026-12-07T12:40:50.5071554Z",
        "prior_utc_ms": 1796647250507,
        "event_type": "LiveKernelEvent",
        "p1": "141",
        "report_id": "b34ada10-00c4-4214-a572-d7570d6c6312",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_141_d5a5bdff6a6e2cc24dc29aeb44b22d16dc7ab_00000000_b34ada10-00c4-4214-a572-d7570d6c6312",
    },
    {
        "prior_record": 47438,
        "prior_utc": "2026-12-07T12:40:50.5298052Z",
        "prior_utc_ms": 1796647250529,
        "event_type": "BlueScreen",
        "p1": "d1",
        "report_id": "c43cb2fc-5721-4bf6-8af9-17dcbe953932",
        "store_path": "C:\\ProgramData\\Microsoft\\Windows\\WER\\ReportQueue\\Kernel_d1_54d5587b3ee50cfbacca667e669d7e442da1268_00000000_7df5e796-0d2f-4aed-89a7-45ff7c1b57dd",
    },
)


def _parse_iso_utc_ms(text):
    if not isinstance(text, str) or not text.endswith("Z"):
        return None
    body = text[:-1]
    if "." in body:
        main_part, frac = body.split(".", 1)
        if not frac.isdigit():
            return None
        frac_us = int((frac + "000000")[:6])
    else:
        main_part, frac_us = body, 0
    try:
        dt = datetime.strptime(main_part, "%Y-%m-%dT%H:%M:%S").replace(microsecond=frac_us, tzinfo=timezone.utc)
    except ValueError:
        return None
    return int(dt.timestamp() * 1000)


def _normalize_store_path(raw_path):
    if not isinstance(raw_path, str):
        return None
    path = raw_path.strip()
    if path.startswith("\\\\?\\"):
        path = path[4:]
    if not path or any(part == ".." for part in path.split("\\")):
        return None
    if not any(path.startswith(prefix) for prefix in WER_STORE_PREFIXES):
        return None
    return path


def _build_wer_index(known_wer):
    if not isinstance(known_wer, (list, tuple)) or not known_wer:
        return None, "missing_or_empty_known_wer_baseline"
    by_report = {}
    by_store = {}
    seen_records = set()
    for entry in known_wer:
        if not isinstance(entry, dict):
            return None, "malformed_known_wer_baseline_entry"
        prior_record = entry.get("prior_record")
        prior_utc = entry.get("prior_utc")
        prior_utc_ms = entry.get("prior_utc_ms")
        event_type = entry.get("event_type")
        p1 = entry.get("p1")
        report_id = entry.get("report_id")
        store_path = _normalize_store_path(entry.get("store_path"))
        if (type(prior_record) is not int or prior_record <= 0 or
                not isinstance(prior_utc, str) or not prior_utc or
                type(prior_utc_ms) is not int or prior_utc_ms <= 0 or
                not isinstance(event_type, str) or not event_type or
                not isinstance(p1, str) or
                not isinstance(report_id, str) or not UUID_RE.fullmatch(report_id.lower()) or
                store_path is None):
            return None, "invalid_known_wer_baseline_entry"
        norm_rep = report_id.lower()
        if prior_record in seen_records or norm_rep in by_report or store_path in by_store:
            return None, "ambiguous_known_wer_baseline"
        seen_records.add(prior_record)
        by_report[norm_rep] = entry
        by_store[store_path] = entry
    return {"by_report": by_report, "by_store": by_store}, None


def _is_wer_candidate(event):
    return (event["channel"] == "Application" and
            event["provider"] == WER_PROVIDER and
            event["id"] == WER_EVENT_ID)


def _parse_wer_event(event):
    if event["level"] != 4:
        return None, "wer_non_info_level"
    raw_xml = event.get("xml")
    msg = event.get("message")
    if not isinstance(raw_xml, str) or not raw_xml.strip() or not isinstance(msg, str) or not msg.strip():
        return None, "missing_wer_payload"
    try:
        root = ET.fromstring(raw_xml)
    except ET.ParseError:
        return None, "invalid_wer_xml"

    ns = {"e": EVENT_NS}
    sys_el = root.find("e:System", ns)
    if sys_el is None:
        return None, "missing_wer_system_node"
    prov_el = sys_el.find("e:Provider", ns)
    eid_el = sys_el.find("e:EventID", ns)
    lvl_el = sys_el.find("e:Level", ns)
    rec_el = sys_el.find("e:EventRecordID", ns)
    ch_el = sys_el.find("e:Channel", ns)
    tc_el = sys_el.find("e:TimeCreated", ns)
    xml_utc_ms = _parse_iso_utc_ms(tc_el.attrib.get("SystemTime") if tc_el is not None else None)
    if (prov_el is None or prov_el.attrib.get("Name") != WER_PROVIDER or
            eid_el is None or eid_el.text != str(WER_EVENT_ID) or
            lvl_el is None or lvl_el.text != "4" or
            rec_el is None or rec_el.text != str(event["record"]) or
            ch_el is None or ch_el.text != "Application" or
            xml_utc_ms is None or abs(xml_utc_ms - event["utc_ms"]) > 1):
        return None, "wer_system_mismatch"

    data_els = root.findall(".//e:EventData/e:Data", ns)
    named = {}
    for el in data_els:
        key = el.attrib.get("Name")
        if key in ("EventName", "P1", "StorePath", "ReportId"):
            if key in named:
                return None, "duplicate_wer_event_data_key"
            named[key] = (el.text or "").strip()
    if len(named) != 4:
        return None, "incomplete_wer_event_data"
    event_type = named["EventName"]
    p1 = named["P1"]
    raw_store = named["StorePath"]
    store_path = _normalize_store_path(raw_store)
    report_id = named["ReportId"].lower()
    if not event_type:
        return None, "missing_wer_event_type"
    if not p1 and event_type != "AppTermFailureEvent":
        return None, "missing_wer_p1"
    if store_path is None:
        return None, "invalid_wer_store_path"
    if not UUID_RE.fullmatch(report_id):
        return None, "invalid_wer_report_id"

    fields = {}
    lines = [line.strip() for line in msg.splitlines()]
    for index, line in enumerate(lines):
        label, separator, value = line.partition(":")
        key = label.rstrip().lower()
        if not separator or key not in ("event name", "p1", "report id", "these files may be available here"):
            continue
        if key in fields:
            return None, "duplicate_wer_message_key"
        if key == "these files may be available here":
            if value or index + 2 >= len(lines) or lines[index + 2]:
                return None, "invalid_wer_message_store_path"
            value = _normalize_store_path(lines[index + 1])
        else:
            value = value.strip()
        fields[key] = value
    if (fields.get("event name") != event_type or fields.get("p1") != p1 or
            fields.get("report id", "").lower() != report_id or
            fields.get("these files may be available here") != store_path):
        return None, "wer_message_mismatch"

    return {
        "event_type": event_type,
        "p1": p1,
        "report_id": report_id,
        "store_path": store_path,
        "utc_ms": event["utc_ms"],
    }, None


def _classify_wer(event, wer_index, wer_index_error):
    if wer_index_error is not None:
        return "safety_hold", {
            "status": "indeterminate_wer",
            "reason": wer_index_error,
            "record": event["record"],
        }
    parsed, parse_err = _parse_wer_event(event)
    if parse_err is not None:
        return "safety_hold", {
            "status": "indeterminate_wer",
            "reason": parse_err,
            "record": event["record"],
        }

    m_rep = wer_index["by_report"].get(parsed["report_id"])
    m_store = wer_index["by_store"].get(parsed["store_path"])
    if m_rep is None and m_store is None:
        return "safety_hold", {
            "status": "new_wer",
            "reason": "no_matching_historical_wer_report",
            "observed": parsed,
        }
    if m_rep is None or m_store is None or m_rep is not m_store:
        return "safety_hold", {
            "status": "unproven_wer",
            "reason": "partial_or_conflicting_wer_identifier_match",
            "observed": parsed,
            "report_id_match": None if m_rep is None else m_rep["prior_record"],
            "store_path_match": None if m_store is None else m_store["prior_record"],
        }

    entry = m_rep
    if parsed["event_type"] != entry["event_type"] or parsed["p1"] != entry["p1"]:
        return "safety_hold", {
            "status": "unproven_wer",
            "reason": "wer_event_type_or_p1_mismatch",
            "observed": parsed,
            "prior_record": entry["prior_record"],
        }
    if event["utc_ms"] <= entry["prior_utc_ms"]:
        return "safety_hold", {
            "status": "indeterminate_wer",
            "reason": "wer_timestamp_not_after_prior_report",
            "observed": parsed,
            "prior_record": entry["prior_record"],
            "prior_utc": entry["prior_utc"],
        }
    return "known_wer_repost", {
        "status": "known_wer_repost",
        "reason": "matched_r3b_preboot_wer_report",
        "observed": parsed,
        "prior_record": entry["prior_record"],
        "prior_utc": entry["prior_utc"],
        "prior_source": "r3b/wer-preboot-match.tsv",
        "matched_fields": ["report_id", "store_path", "event_type", "p1"],
    }


def allowed_application(event):
    # Port of Get-Evox2AllowedAppReason in hip4c4_r2_phase_b.py.
    if event["channel"] != "Application" or event["level"] != 4 or not event["message"].strip():
        return False
    provider, code, msg = (event[k] for k in ("provider", "id", "message"))
    if provider == "Microsoft-Windows-Security-SPP":
        if code == 16384:
            return bool(re.fullmatch(r"Successfully scheduled Software Protection service for re-?start at .+\. Reason: RulesEngine\.",
                                     msg, re.I) or ("rulesengine" in msg.lower() and
                                     re.search(r"ソフトウェア保護サービス.*再起動をスケジュールしました", msg)))
        return code == 16394 and msg == "Offline downlevel migration succeeded."
    return (provider == "SecurityCenter" and code == 15 and
            msg == "Updated Windows Defender status successfully to SECURITY_PRODUCT_STATE_ON.")


def classify(event):
    if allowed_application(event):
        return "allowed_info"
    if (event["channel"] == "System" and event["provider"] == WU and event["level"] == 4 and
            event["id"] in (44, 43, 19) and event["package"] == "KB2267602" and
            re.fullmatch(r"\d+\.\d+\.\d+(?:\.\d+)?", event["version"]) and
            re.search(r"KB2267602|Microsoft Defender", event["message"], re.I) and
            not any(k.upper() != "KB2267602" for k in re.findall(r"\bKB\d+\b", event["message"], re.I))):
        return "defender_pending"
    return "safety_hold"


class EventAudit:
    def __init__(self, initial, *, known_wer=KNOWN_WER_REPOSTS):
        if set(initial) != set(CHANNELS) or any(type(v) is not int or v <= 0 for v in initial.values()):
            raise ValueError("invalid initial event cursor")
        self.cursors = initial.copy()
        self.initial_sum = sum(initial.values())
        self.totals = dict.fromkeys(COUNTS, 0)
        self.pending = []
        self.disturbed = False
        self.wer_index, self.wer_index_error = _build_wer_index(known_wer)
        self.wer_audits = []

    def ingest(self, channels):
        if set(channels) != set(CHANNELS):
            raise ValueError("missing event channel")
        new_cursors = {}
        records = []
        for channel in CHANNELS:
            data = channels[channel]
            before, after, oldest = (data[k] for k in ("before", "after", "oldest"))
            if (data["status"] != "ok" or any(type(v) is not int for v in (before, after, oldest, data["count"])) or
                    not 0 < oldest <= before == self.cursors[channel] <= after or
                    data["count"] != len(data["records"]) or after - before != data["count"]):
                raise ValueError(f"{channel} cursor, query, or raw count disagreement")
            for number, event in enumerate(data["records"], before + 1):
                if (event["channel"] != channel or type(event["record"]) is not int or event["record"] != number or
                        any(type(event[k]) is not int or event[k] < 0 for k in ("id", "level", "utc_ms")) or
                        any(not isinstance(event[k], str) for k in ("provider", "message", "package", "version", "correlation"))):
                    raise ValueError(f"{channel} malformed, duplicate or missing event")
                records.append(event)
            new_cursors[channel] = after
        self.cursors = new_cursors
        classified = []
        for event in records:
            wer_audit = None
            if _is_wer_candidate(event):
                label, wer_audit = _classify_wer(event, self.wer_index, self.wer_index_error)
            else:
                label = classify(event)
            if label == "defender_pending":
                prior = self.pending
                if (event["id"] == 44 and not prior) or (prior and event["id"] == (43 if len(prior) == 1 else 19)
                        and all(event[k] == prior[0][k] for k in ("package", "version", "correlation"))
                        and event["utc_ms"] >= prior[-1]["utc_ms"]):
                    prior.append(event)
                    if len(prior) != 3:
                        continue
                    classified.extend((row, "perf_disturbance", None) for row in prior)
                    self.pending = []
                    self.disturbed = True
                    continue
                classified.extend((row, "safety_hold", None) for row in prior)
                self.pending = []
                label = "safety_hold"
            elif event["channel"] == "System" and self.pending:
                classified.extend((row, "safety_hold", None) for row in self.pending)
                self.pending = []
            classified.append((event, label, wer_audit))
        return self.count(classified)

    def finish(self):
        rows = self.count([(row, "safety_hold", None) for row in self.pending])
        self.pending = []
        if sum(self.totals.values()) != sum(self.cursors.values()) - self.initial_sum:
            raise ValueError("classified count differs from raw cursor delta")
        return rows

    def count(self, rows):
        out = []
        for event, label, wer_audit in rows:
            self.totals[label] += 1
            item = {"channel": event["channel"], "record": event["record"], "class": label}
            if wer_audit is not None:
                item["wer"] = wer_audit
                self.wer_audits.append({"channel": event["channel"], "record": event["record"],
                                        "class": label, **wer_audit})
            out.append(item)
        return out
