# Optional GNU Make entry point for a trusted course Makefile which includes
# $(AM_HOME)/Makefile. All compilation is delegated to the selected ECOS SDK.
ifneq ($(ARCH),riscv32-ecos)
$(error Set ARCH=riscv32-ecos for ECOS AM)
endif
ifeq ($(strip $(SRCS)),)
$(error Set SRCS to project-relative C or assembly files)
endif
ECOS_AM_ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
PYTHON ?= python3
export SRCS NAME BOARD MAINARGS DEVICES NO_ARGS FRAMES ECOS_OUT
.PHONY: image run
image run:
	@"$(PYTHON)" "$(ECOS_AM_ROOT)/model/make.py" $@
