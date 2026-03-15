# generated from ament/cmake/core/templates/nameConfig.cmake.in

# prevent multiple inclusion
if(_parallelController_RT_CONFIG_INCLUDED)
  # ensure to keep the found flag the same
  if(NOT DEFINED parallelController_RT_FOUND)
    # explicitly set it to FALSE, otherwise CMake will set it to TRUE
    set(parallelController_RT_FOUND FALSE)
  elseif(NOT parallelController_RT_FOUND)
    # use separate condition to avoid uninitialized variable warning
    set(parallelController_RT_FOUND FALSE)
  endif()
  return()
endif()
set(_parallelController_RT_CONFIG_INCLUDED TRUE)

# output package information
if(NOT parallelController_RT_FIND_QUIETLY)
  message(STATUS "Found parallelController_RT: 0.0.0 (${parallelController_RT_DIR})")
endif()

# warn when using a deprecated package
if(NOT "" STREQUAL "")
  set(_msg "Package 'parallelController_RT' is deprecated")
  # append custom deprecation text if available
  if(NOT "" STREQUAL "TRUE")
    set(_msg "${_msg} ()")
  endif()
  # optionally quiet the deprecation message
  if(NOT ${parallelController_RT_DEPRECATED_QUIET})
    message(DEPRECATION "${_msg}")
  endif()
endif()

# flag package as ament-based to distinguish it after being find_package()-ed
set(parallelController_RT_FOUND_AMENT_PACKAGE TRUE)

# include all config extra files
set(_extras "")
foreach(_extra ${_extras})
  include("${parallelController_RT_DIR}/${_extra}")
endforeach()
