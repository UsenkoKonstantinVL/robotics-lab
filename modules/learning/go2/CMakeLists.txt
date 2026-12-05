if(BUILD_TESTING)
  find_package(Python3 3.10 REQUIRED COMPONENTS Interpreter)
  add_test(
    NAME learning.go2.launcher
    COMMAND "${Python3_EXECUTABLE}" -B -m unittest discover
      -s "${CMAKE_CURRENT_SOURCE_DIR}/tests"
      -p "test_*.py"
  )
endif()
