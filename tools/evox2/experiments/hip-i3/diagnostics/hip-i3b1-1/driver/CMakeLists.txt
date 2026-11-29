set(LLAMA_EVOX2_HIP_INCLUDE_DIR "" CACHE PATH "Pinned TheRock HIP headers for the diagnostic executable")
if (NOT IS_ABSOLUTE "${LLAMA_EVOX2_HIP_INCLUDE_DIR}" OR
        NOT EXISTS "${LLAMA_EVOX2_HIP_INCLUDE_DIR}/hip/hip_runtime_api.h")
    message(FATAL_ERROR "Set LLAMA_EVOX2_HIP_INCLUDE_DIR to the approved TheRock include directory")
endif()

add_executable(evox2-model-load-diag model-load-diag.cpp)
target_compile_features(evox2-model-load-diag PRIVATE cxx_std_17)
target_compile_definitions(evox2-model-load-diag PRIVATE __HIP_PLATFORM_AMD__ NOMINMAX WIN32_LEAN_AND_MEAN _WIN32_WINNT=0x0A00 WINVER=0x0A00)
target_include_directories(evox2-model-load-diag PRIVATE "${LLAMA_EVOX2_HIP_INCLUDE_DIR}" "${PROJECT_SOURCE_DIR}/vendor")
target_link_libraries(evox2-model-load-diag PRIVATE llama dxgi psapi)
