# Confirm custom Agent sources

Ask only when a native source conflict or relocation needs the user's decision. Identify the affected Agent and source paths. Explain which definition or host reference each supported option would use, including the effect on relative references. Recommend a choice when the evidence supports it, and keep the conflicting inputs intact while the decision is pending.

## Prompt

> The `<agent>` Agent currently uses `<current source path>`. \<Reason a decision is needed\>
>
> - **A. \<First supported choice\>.** \<Effect on this Agent\>
> - **B. \<Second supported choice\>.** \<Effect on this Agent\>
>
> You can reply **A** or **B**.

If no supported source or relocation is established, identify the missing decision and leave the affected Agent pending.
