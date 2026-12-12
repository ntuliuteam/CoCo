#IM_CONCURRENCY means the number of cores
import os

def generate_rcs(num_tasks, num_cores, task_core_mapping, iteration):
    """
    Generates an rcS script for task execution with the specified task-to-core mapping.
    """

    file_path = f"/home/guochu/gem5/parsec_full_system_images/benchmarks/co_optimization/16c/flu/optimized_16_flu_{iteration}.rcS"

    with open(file_path, "w") as f:
        # Write the script line by line
        f.write("#!/bin/sh\n\n")
        f.write(f"# Optimized rcS script for task mapping - Iteration {iteration}\n\n")
        f.write(f"export IM_CONCURRENCY=16 \n")    
        f.write("cd /parsec/install/bin\n\n")
        
        # Prepare the system
        f.write("/sbin/m5 switchcpu\n")
        f.write("/sbin/m5 dumpstats\n")
        f.write("/sbin/m5 resetstats\n\n")

        # Assign tasks to cores using taskset
        for task_id, core in task_core_mapping.items():
            f.write(f"/sbin/m5 pin {core} ./fluidanimate 16 5 /parsec/install/inputs/fluidanimate/in_300K_part{task_id}.fluid /parsec/install/inputs/fluidanimate/out_part{task_id}.fluid &\n")

        # Wait for all tasks to finish
        f.write("\nwait\n\n")

        # Capture final stats
        f.write("/sbin/m5 dumpstats\n")
        f.write("echo \"Done :D\"\n\n")
        
        # Exit simulation
        f.write("/sbin/m5 exit\n")
        f.write("/sbin/m5 exit\n")

    #print(f"Generated task mapping script: {file_path} with IM_CONCURRENCY={im_concurrency}")
    return file_path  # Return the script path for execution
