# Minimal module interpreter for generated mock fixtures only.
# Run scenarios in separate processes. Never source site or user modules.
set loaded {}
set env(MODULEPATH) [lindex $argv 0]
proc module-whatis {args} {}
proc module-info {action mode} {expr {$action eq "mode" && $mode eq "load"}}
proc is-loaded {name} {
    expr {[active $name] || [lsearch -glob $::loaded "$name/*"] >= 0}
}
proc setenv {key value} {set ::env($key) $value}
proc prepend-path {args} {
    lassign [lrange $args end-1 end] key value
    if {![info exists ::env($key)]} {set ::env($key) "/system"}
    set ::env($key) "$value:$::env($key)"
}
proc active {name} {expr {[lsearch -exact $::loaded $name] >= 0}}
proc conflict {name} {
    foreach m $::loaded {
        if {$m eq $name || [string first "$name/" $m] == 0} {error "conflict $name"}
    }
}
proc prereq {name} {if {![active $name]} {error "missing prerequisite $name"}}
proc module {action name} {
    if {$action ne "load"} {error "unexpected action $action"}
    if {[active $name]} {return}
    foreach dir [split $::env(MODULEPATH) :] {
        set file [file join $dir $name]
        if {[file isfile $file]} {
            uplevel #0 [list source $file]
            lappend ::loaded $name
            return
        }
    }
    error "unresolved module $name"
}
proc depends-on {name} {module load $name}
proc expectConflict {name} {
    if {![catch {module load $name} msg] || ![string match "conflict *" $msg]} {
        error "expected a conflict for $name, got $msg"
    }
}
lassign $argv entrances entry foundation lane requested hdf nc wrong
module load $entry
if {[is-loaded cray-mpich]} {error "mock preloaded Cray MPICH before lane selection"}
foreach {key suffix} {
    CPATH /include LIBRARY_PATH /lib64 LD_LIBRARY_PATH /lib64
    PKG_CONFIG_PATH /share/pkgconfig CMAKE_PREFIX_PATH {} PATH /bin MANPATH /share/man
} {
    if {[lindex [split $env($key) :] 0] ne "$foundation$suffix"} {error "wrong $key"}
}
if {[active cse/zlib/1.3.1]} {error "unwanted Foundation module"}
if {$lane ne "base"} {
    module load $lane
    expectConflict [expr {$lane eq "Serial" ? "MPI" : "Serial"}]
}
if {$lane eq "MPI" && $env(CSE_COMPILER) eq "cce"} {
    prereq cray-mpich/$env(CSE_MPI_VERSION)
}
if {$wrong ne "-"} {
    module load $wrong
    expectConflict $requested
} else {
    module load $requested
    foreach name [list $hdf $nc $requested] {
        if {$name ne "-" && ![active $name]} {error "missing $name"}
    }
}
puts [join $loaded " "]
