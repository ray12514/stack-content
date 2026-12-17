# Trial 002 mock load inventory

[Back to the module map](FOUNDATION-AND-MODULES.md)

All eight compiler surfaces produced the same 43 package requests after normalizing the MPI directory name. This snapshot uses the synthetic model in [mock-cse-modules.py](scripts/mock-cse-modules.py) and Spack 1.2.2. The full per-request completion sequence is recorded in the local mock’s `loads.json`.

## Compiler and MPI entry paths

Read each row left to right. These are simulated module completion events. Only the entrance and selector are requested directly. For Serial, choose `Serial` instead of the MPI column. Core and Common require no selector. Names starting with `mock/` are inert site fixtures. Versioned Cray MPICH modules are also synthetic. Their examples exercise the selector and do not establish a site version. The Cray GCC interface sets wrapper variables without an additional provider module load.

| Model | Provider and entry | Additional completions for MPI | Backing lane |
|---|---|---|---|
| blueback gcc | `cse/gcc/12.5.0` → `cse/init-GCC` | `MPI` | mpi-cray-mpich |
| blueback cce | `mock/cce` → `cse/init-CCE` | `cray-mpich/9.1.0` → `MPI` | mpi-cray-mpich |
| fran gcc | `cse/gcc/12.5.0` → `cse/init-GCC` | `MPI` | mpi-cray-mpich |
| fran cce | `mock/cce` → `cse/init-CCE` | `cray-mpich/9.0.1` → `MPI` | mpi-cray-mpich |
| raider gcc | `cse/gcc/12.5.0` → `cse/init-GCC` | `cse/openmpi/4.1.8` → `MPI` | mpi-openmpi |
| raider aocc | `mock/aocc` → `cse/init-AOCC` | `cse/openmpi/4.1.8` → `MPI` | mpi-openmpi |
| wheat gcc | `cse/gcc/12.5.0` → `cse/init-GCC` | `cse/openmpi/4.1.8` → `MPI` | mpi-openmpi |
| wheat intel-oneapi-compilers | `mock/intel-oneapi-compilers` → `cse/init-Intel` | `cse/openmpi/4.1.8` → `MPI` | mpi-openmpi |

## Package requests on each surface

The last column gives the direct Tcl edge modeled for NetCDF. Follow the NetCDF-C row to reach HDF5. A dash means the fixture supplies no modeled public dependency for that request. Other concrete dependencies must be read from the live audit. Versions marked `0.0.mock` are intentionally unpinned placeholders. Never copy them into a live module command.

| Group | Requested public module | Direct model load |
|---|---|---|
| core | `cse/cmake/3.31.12` | — |
| core | `cse/cmake/4.4.2` | — |
| core | `cse/ninja/0.0.mock` | — |
| core | `cse/pkgconf/0.0.mock` | — |
| core | `cse/git/0.0.mock` | — |
| core | `cse/python/3.8.20` | — |
| core | `cse/python/3.10.20` | — |
| core | `cse/python/3.12.13` | — |
| core | `cse/gsl/2.6` | — |
| core | `cse/gsl/2.8` | — |
| core | `cse/sqlite/3.51.2` | — |
| core | `cse/sqlite/3.53.1` | — |
| core | `cse/miniforge3/26.9.4-1` | — |
| common | `cse/netlib-lapack/3.10.1` | — |
| common | `cse/netlib-lapack/3.12.1` | — |
| common | `cse/gnuplot/5.4.10` | — |
| common | `cse/gnuplot/6.0.0` | — |
| serial | `cse/hdf5/1.10.6` | — |
| serial | `cse/hdf5/2.1.0` | — |
| serial | `cse/netcdf-c/4.9.2` | `cse/hdf5/1.10.6` |
| serial | `cse/netcdf-c/4.10.0` | `cse/hdf5/2.1.0` |
| serial | `cse/netcdf-fortran/4.6.0` | `cse/netcdf-c/4.9.2` |
| serial | `cse/netcdf-fortran/4.6.2` | `cse/netcdf-c/4.10.0` |
| serial | `cse/netcdf-cxx4/4.3.1-netcdf4.9.2-hdf51.10.6` | `cse/netcdf-c/4.9.2` |
| serial | `cse/netcdf-cxx4/4.3.1-netcdf4.10.0-hdf52.1.0` | `cse/netcdf-c/4.10.0` |
| serial | `cse/fftw/3.3.10` | — |
| serial | `cse/fftw/3.3.11` | — |
| serial | `cse/boost/1.81.0` | — |
| serial | `cse/boost/1.90.0` | — |
| mpi | `cse/hdf5/1.10.6` | — |
| mpi | `cse/hdf5/2.1.0` | — |
| mpi | `cse/netcdf-c/4.9.2` | `cse/hdf5/1.10.6` |
| mpi | `cse/netcdf-c/4.10.0` | `cse/hdf5/2.1.0` |
| mpi | `cse/netcdf-fortran/4.6.0` | `cse/netcdf-c/4.9.2` |
| mpi | `cse/netcdf-fortran/4.6.2` | `cse/netcdf-c/4.10.0` |
| mpi | `cse/netcdf-cxx4/4.3.1-netcdf4.9.2-hdf51.10.6` | `cse/netcdf-c/4.9.2` |
| mpi | `cse/netcdf-cxx4/4.3.1-netcdf4.10.0-hdf52.1.0` | `cse/netcdf-c/4.10.0` |
| mpi | `cse/fftw/3.3.10` | — |
| mpi | `cse/fftw/3.3.11` | — |
| mpi | `cse/boost/1.81.0` | — |
| mpi | `cse/boost/1.90.0` | — |
| mpi | `cse/dakota/6.23.0` | — |
| mpi | `cse/dakota/6.24.0` | — |

The two C++ rows in each payload lane have different dependency-qualified filenames despite sharing a binding version. For example, loading the newer Serial C++ binding on the simulated GCC surface completed in this order.

1. `cse/gcc/12.5.0`
2. `cse/init-GCC`
3. `Serial`
4. `cse/hdf5/2.1.0`
5. `cse/netcdf-c/4.10.0`
6. `cse/netcdf-cxx4/4.3.1-netcdf4.10.0-hdf52.1.0`

The model rejected the opposite HDF5 in all 96 binding scenarios. A real module manager can auto-swap providers or keep dependencies loaded after unloading a parent. Verify the actual list, module origins and linked objects on each target.
