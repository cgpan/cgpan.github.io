---
title: References and citation
description: How to cite pytlverse, the tlverse R packages it ports, and the methods behind targeted learning and optimal treatment rules.
lede: pytlverse stands on the tlverse. Please cite the paper that introduced pytlverse and the R packages it ports.
---

## Citing pytlverse

> Pan, C., Li, Y., Harris, T., & Suk, Y. (2026). *Estimating Optimal Dynamic Treatment Regimes for Personalized
> Education: A Tutorial and Applications with Machine Learning*. arXiv:2610.10843.
> [https://doi.org/10.48550/arXiv.2610.10843](https://doi.org/10.48550/arXiv.2610.10843)

```bibtex
@misc{pan2026estimating,
  title         = {Estimating Optimal Dynamic Treatment Regimes for Personalized Education:
                   A Tutorial and Applications with Machine Learning},
  author        = {Pan, Chenguang and Li, Yuxuan and Harris, Thomas and Suk, Youmi},
  year          = {2026},
  eprint        = {2610.10843},
  archivePrefix = {arXiv},
  doi           = {10.48550/arXiv.2610.10843},
  url           = {https://arxiv.org/abs/2610.10843}
}
```

The repository's `CITATION.cff` holds the same reference, and GitHub shows it under "Cite this repository".

## The tlverse R packages

- Coyle, J., Hejazi, N., Malenica, I., Phillips, R., & Sofrygin, O. *sl3: Pipelines for Machine Learning and Super
  Learning*. R package version 1.4.5. [https://doi.org/10.5281/zenodo.1342293](https://doi.org/10.5281/zenodo.1342293)
- Coyle, J. *tmle3: The Extensible TMLE Framework*. R package version 0.2.0.
  [https://doi.org/10.5281/zenodo.4603358](https://doi.org/10.5281/zenodo.4603358)
- Malenica, I., Coyle, J., & van der Laan, M. *tmle3mopttx: Targeted Maximum Likelihood Estimation of the Mean
  under Optimal Individualized Treatment*. R package version 1.0.0.
  [https://github.com/tlverse/tmle3mopttx](https://github.com/tlverse/tmle3mopttx)
- Coyle, J. R., & Hejazi, N. S. (2018). origami: A Generalized Framework for Cross-Validation in R. *Journal of
  Open Source Software*, 3(21), 512. [https://doi.org/10.21105/joss.00512](https://doi.org/10.21105/joss.00512)

## Methods

- van der Laan, M. J., & Rubin, D. (2006). Targeted maximum likelihood learning. *The International Journal of
  Biostatistics*, 2(1).
- van der Laan, M. J., Polley, E. C., & Hubbard, A. E. (2007). Super learner. *Statistical Applications in Genetics
  and Molecular Biology*, 6(1).
- van der Laan, M. J., & Rose, S. (2011). *Targeted Learning: Causal Inference for Observational and Experimental
  Data*. Springer.
- Luedtke, A. R., & van der Laan, M. J. (2016). Super-learning of an optimal dynamic treatment rule. *The
  International Journal of Biostatistics*, 12(1), 305-332.

## Acknowledgements

pytlverse would not exist without the tlverse team. Its design, its estimators and much of its documentation follow
sl3 (Jeremy Coyle, Nima Hejazi, Oleg Sofrygin, Ivana Malenica and Rachael Phillips, with Weixin Cai, Yulun Wu and
Hugh Jiang), tmle3 (Jeremy Coyle, with Nima Hejazi), tmle3mopttx (Ivana Malenica, Jeremy Coyle and Mark van der
Laan, with Haodong Li) and origami (Jeremy Coyle, Nima Hejazi, Ivana Malenica and Rachael Phillips). The ported
numerical routines follow R and the R packages glmnet, xgboost, ranger, Rsolnp, nnls and speedglm. The layout of
this guide follows the [tlverse workshops](https://tlverse.org/tlverse-workshops/).

## License

pytlverse is licensed under the GNU General Public License, version 3, the license of the R packages it translates.
The code examples in this guide may be reused under the same license.
