# CoCo (coherence-aware co-optimization)

A coherence-aware co-optimization framework for many-core systems that jointly optimizes task placement and network routing. It captures the interplay between cache coherence behavior and NoC communication through a unified cost model, providing a system-level view of their combined impact on application execution. It combines coherence-guided task mapping (CGTM) with reinforcement-learning-based directional weight routing (RLDWR) to reduce coherence overhead, network congestion, and overall execution cost.

<div align="center">
  <img src="docs/workflow_updated2.jpg" alt="workflow" width="600"/>
</div>

#How to use it
-------------------------------------------------------------------------------------------------------------

CoCo is implemented and executed within the gem5 environment. Therefore, the entire co-optimization directory must be placed under gem5/configs/ before execution.

To run CoCo, navigate to the graph_build directory and execute:

python co.py

The script can be executed directly within the gem5 environment. You can modify runner.py to specify the target system and workloads for CoCo.

CoCo uses CCTA (https://github.com/ntuliuteam/CCTA) to extract runtime cache-coherence metrics and CoTAM (https://github.com/ntuliuteam/CoTAM) to construct a coherence-aware task graph. Both are integrated into CoCo's task mapping process. Please ensure that CCTA and CoTAM are installed and properly configured before running CoCo.


#Results
-------------------------------------------------------------------------------------------------------------

Please refer to the paper.



#Project Information
-------------------------------------------------------------------------------------------------------------

Copyright (c) HP-NTU Digital Manufacturing Corporate Lab, Nanyang Technological University, Singapore.

If you find our model helps your research, please consider citing it: 

```bib
@misc{xiong2026coherencecontrolbridgingmanycore,
      title={Coherence in Control: Bridging Many-Core Mapping and Routing through Cost Unification}, 
      author={Guochu Xiong and Xiangzhong Luo and Weichen Liu},
      year={2026},
      eprint={2607.19158},
      archivePrefix={arXiv},
      primaryClass={cs.DC},
      url={https://arxiv.org/abs/2607.19158}, 
}
```
Contributors: Guochu Xiong, Xiangzhong Luo and Weichen Liu.

If you have any comments, questions, or suggestions please create an issue on github or contact us via email.

Guochu Xiong<guochu001 [AT] e [DOT] ntu [DOT] edu [DOT] sg>
