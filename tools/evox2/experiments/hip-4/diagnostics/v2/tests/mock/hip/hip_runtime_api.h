#pragma once

struct mock_event;
using hipEvent_t = mock_event *;
using hipStream_t = void *;
enum hipError_t { hipSuccess, hipErrorInvalidValue, hipErrorOutOfMemory, hipErrorNotReady };
constexpr unsigned hipEventDefault = 0;

hipError_t hipEventCreateWithFlags(hipEvent_t * event, unsigned flags);
hipError_t hipEventRecord(hipEvent_t event, hipStream_t stream);
hipError_t hipEventElapsedTime(float * ms, hipEvent_t first, hipEvent_t last);
hipError_t hipEventDestroy(hipEvent_t event);
