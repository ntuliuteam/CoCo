import subprocess
import telnetlib
import time
import socket
import os
#from extract_network_stats import parse_stats, write_dicts_to_file

def is_port_open(host, port):
    """Check if a port is open on the given host."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.connect((host, port))
        s.shutdown(socket.SHUT_RDWR)
        return True
    except Exception:
        return False
    finally:
        s.close()

def is_file_stable(file_path, wait_time=10, min_size=100):
    """Check if a file has stabilized in size to ensure data integrity."""
    if not os.path.exists(file_path):
        return False

    initial_size = os.path.getsize(file_path)
    if initial_size < min_size:
        return False

    time.sleep(wait_time)
    final_size = os.path.getsize(file_path)

    return initial_size == final_size  # True if file size is stable

def wait_for_port(host, port, timeout=300):
    """Wait for a given port to open within a timeout period."""
    start_time = time.time()
    while time.time() - start_time < timeout:
        if is_port_open(host, port):
            print(f"? Port {port} is now open!")
            return True
        print(f"? Waiting for port {port} to open...")
        time.sleep(30)  # Check every 30 seconds
    print(f"? Port {port} did not open within {timeout} seconds.")
    return False

#def run_gem5_simulation(rcs_script, output_dir="/data/guochu/gem5/3paper/16c/coherence-aware/add_NoC_metrcis/flu"):
def run_gem5_simulation(rcs_script, best_weights, output_dir="/data/guochu/gem5/5paper/MARCO/64c/flu"):
    """
    Run the gem5 simulation with the given rcS script.
    
    Args:
        rcs_script (str): Path to the rcS script for task mapping.
        output_dir (str): Directory where simulation output will be stored.

    Returns:
        subprocess.Popen: The running simulation process.
    """
    os_command = (
        f"bash -l -c '/home/guochu/gem5/build/X86_MESI_Two_Level/gem5.opt "
        f"--outdir={output_dir} "
        f"/home/guochu/gem5/configs/deprecated/example/fs_3466.py "
        f"--kernel=/home/guochu/gem5/parsec_full_system_images/binaries/x86_64-vmlinux-2.6.28.4-smp "
        f"--disk=/home/guochu/gem5/parsec_full_system_images/disks/x86root-parsec.img "
        f"--script={rcs_script} "
        f"--network=garnet --num-cpus=64 --num-dirs=64 --ruby --num-l2caches=64 "
        f"--topology=Mesh_westfirst --mesh-rows=8 --link-weight={best_weights} '" 
    )

    print(f"?? Running gem5 with command:\n{os_command}")

    sim_process = subprocess.Popen(os_command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return sim_process  # Return process for later termination

def connect_to_telnet():
    """Connect to gem5 via telnet in tmux session."""
    
    # Ensure tmux session exists
    subprocess.run("tmux new-session -d -s 21", shell=True)

    # Wait until port 3456 is available
    if wait_for_port('localhost', 3466):
        tmux_command = "tmux send-keys -t 21 'telnet localhost 3466' C-m"
        subprocess.run(tmux_command, shell=True)
        print("? Telnet connection initiated in tmux session.")

def terminate_simulation(sim_process):
    """Gracefully terminate the gem5 simulation process."""
    try:
        sim_process.terminate()
        sim_process.wait(timeout=10)
        print("?? gem5 simulation terminated successfully.")
    except subprocess.TimeoutExpired:
        print("? gem5 simulation did not terminate in time, force killing it.")
        os.kill(sim_process.pid, 9)

def ICN_env(rcs_script,best_weights):
    """
    Execute the gem5 simulation with task mapping, connect via telnet, and extract statistics.

    Args:
        rcs_script (str): Path to the task mapping rcS script.
    """
    # Start gem5 with the given rcS script
    sim_process = run_gem5_simulation(rcs_script,best_weights)

    # Wait for gem5 to open port 3458 for telnet
    if wait_for_port('localhost', 3466):
        connect_to_telnet()

    # Wait for gem5 to finish
    sim_process.wait()

    # Extract statistics (modify this path as needed)
    #stats_file = "/data/guochu/gem5/3paper/16c/coherence-aware/add_NoC_metrcis/flu/stats.txt"
    stats_file = "/data/guochu/gem5/5paper/MARCO/64c/flu/stats.txt"

    # Wait until the stats file is stable
    while not os.path.exists(stats_file) or not is_file_stable(stats_file):
        print(f"? Waiting for {stats_file} to be stable...")
        time.sleep(30)
    #output_file = "/data/guochu/gem5/3paper/4c_routing/vips/network_stats.txt"
    
    
    #dicts = parse_stats(stats_file,num_cores=4)
    #write_dicts_to_file(dicts, output_file)
    # After collecting stats, terminate the simulation
    terminate_simulation(sim_process)

    print("? Simulation and statistics collection completed.")
    
    #return dicts