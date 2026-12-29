# The assembler does not emit dependencies for .incbin. The SDK fingerprint
# includes the content of all extra_inputs, even with unchanged timestamps.
get_filename_component(_am_generated "${ECOS_PROJECT_CONFIG}" DIRECTORY)
set_property(SOURCE ${ECOS_APP_SOURCES} APPEND PROPERTY OBJECT_DEPENDS
    "${_am_generated}/configuration.fingerprint")
target_compile_options(firmware PRIVATE -Xassembler "-I${CMAKE_CURRENT_SOURCE_DIR}/app")
