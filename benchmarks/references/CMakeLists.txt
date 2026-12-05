cmake_minimum_required(VERSION 3.20)
project(TezzNativeReferenceBenchmarks LANGUAGES CXX)

find_package(Torch CONFIG REQUIRED)
add_executable(dense_classifier_libtorch dense_classifier.cpp)
add_executable(cnn_classifier_libtorch dense_classifier.cpp)
target_compile_definitions(cnn_classifier_libtorch PRIVATE TEZZ_REFERENCE_CNN=1)
separate_arguments(torch_compile_flags NATIVE_COMMAND "${TORCH_CXX_FLAGS}")

foreach(reference IN ITEMS dense_classifier_libtorch cnn_classifier_libtorch)
  target_compile_features(${reference} PRIVATE cxx_std_20)
  target_compile_options(${reference} PRIVATE ${torch_compile_flags})
  target_link_libraries(${reference} PRIVATE ${TORCH_LIBRARIES})
  if(TARGET torch_cuda)
    target_compile_definitions(${reference} PRIVATE TEZZ_REFERENCE_CUDA=1)
  endif()
endforeach()

file(GLOB torch_dlls "${TORCH_INSTALL_PREFIX}/lib/*.dll")
if(WIN32 AND torch_dlls)
  # Both executable targets share their output directory. Copy the runtime once.
  add_custom_target(reference_torch_runtime
    COMMAND ${CMAKE_COMMAND} -E make_directory "$<TARGET_FILE_DIR:dense_classifier_libtorch>"
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
      ${torch_dlls} "$<TARGET_FILE_DIR:dense_classifier_libtorch>"
    VERBATIM)
  add_dependencies(dense_classifier_libtorch reference_torch_runtime)
  add_dependencies(cnn_classifier_libtorch reference_torch_runtime)
endif()
