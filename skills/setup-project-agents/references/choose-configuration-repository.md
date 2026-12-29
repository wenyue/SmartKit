# Choose the configuration repository

Use this step after the user selects separate repository maintenance or restoration and a source decision remains open. Reuse the user's clear answers and any applicable accepted fields. Treat a requested change without a new value as an open decision even if the old value is recorded. For restoration, reusing a binding without asking requires a matching successful local receipt or the user's clear choice of that source. Show a copied binding as a proposed source only when the user has yet to confirm it.

Lead with the Git address if missing. Ask for any still-missing branch. Confirm the exact directory relative to the repository. Include that directory when proposing or confirming a saved binding. Accept the applicable values in one reply if the user knows them. When proposing a verified default branch or entry, show the value and ask the user to confirm it. Use only the user's accepted values for binding. A business remote, another repository, or a different checkout supplies no source authority.

Use a credential-free HTTPS repository address for GitHub or GitHub Enterprise. The `owner/repository` shorthand means github.com. The repository must belong to the authenticated personal account, and credentials stay in the existing credential facilities. Restoration requires an existing repository and backup entry. For initialization, obtain explicit authority to create the named repository at the stated visibility when creation is needed, even if the user has supplied the owner and name. A new project entry also needs an accepted backup scope.

Default to private. Use a public repository only by explicit choice. Explain that a public push exposes complete selected files, any included OpenWiki content and the pushed Git history. Choosing a source alone does not authorize publication.

## Prompt for a missing address

> What is the Git address of your configuration repository? You can paste an address like `https://github.com/your-name/project-config.git`.
>
> If you already know the branch and project entry, include them too. For example, `your-name/project-config, main, my-project`.

## Prompt to confirm a copied binding

> This checkout has a saved source of `<repository>`, branch `<branch>`, project entry `<entry>`. Should I use that source? You can reply **use it** or give me the values to change.

## Prompt for the remaining details

> I have the repository address. Which branch and project entry should I use? You can reply with both, for example `main, my-project`.

When only one field is missing, ask for that field alone. When the remote default has been verified, offer it by name, for example “The repository's default branch is `main`. Should I use it?”

## Prompt to authorize a new repository

> Should I create the `<visibility>` configuration repository `<owner>/<repository>`, or would you like to use an existing one? You can reply **create it** or send the existing Git address.
