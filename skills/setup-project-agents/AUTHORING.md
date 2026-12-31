# Authoring Decisions

## Keep full setup, restoration, and synchronization separate

These routes can produce similar-looking files but establish different results. Full setup reassesses project guidance and Agents and prepares CodeGraph; restoration preserves accepted backup bytes; local synchronization renders established inputs. A copied setup marker or converged configuration cannot substitute for full setup success. Operation selection therefore stays ahead of route-specific prerequisites.

## Treat local usability and backup identity as independent facts

A fresh checkout can contain useful configuration without proof of a prior backup application. Assess usability and source identity separately to avoid selecting an unconfirmed source or overwriting working files.

## Use one installed implementation throughout Setup

Inspection, migration, initialization and upgrade must interpret the same schema and blueprints. Fetching a different SmartKit release at initialization could invalidate decisions made during inspection. The project configuration repository and declared external Skills have their own sources and acquisition rules.

## Let writers own individual artifacts and Setup own the set

The public writer owns every blueprint Candidate and its review. Initialization can reuse an accepted Candidate from the applied backup because registration stages its verified bytes and seals them like newly authored outputs. Repository agreement alone says nothing about whether the content still meets the blueprint. Setup establishes the generation order before writing, and generated Skills may depend only on earlier Skills in that set. This keeps each result usable when accepted and avoids a second pass that deliberately restores circular dependencies. Setup checks the combined result and links in the final project layout before finish, after registration when reuse supplies the staged files. Individual passes cannot prove combined coverage, while direct controller repairs would break their accepted fingerprints and Author ownership.

Pass a Skill blueprint's whole resource directory and let the writer interpret accepted fixed-content inputs. Initialization seals registered output bytes through application. Upgrades use reviewed files at their canonical locations. This keeps blueprint authoring independently usable and prevents Setup from becoming a second source of content requirements; the temporary seal does not restrict later project-owned edits.

## Upgrade the working configuration directly

An initialized project already has an owner, a recorded baseline and inspectable configuration. Use the installed SmartKit release for that upgrade, leave accepted partial edits visible for repair, and keep the previous version until verification succeeds. The initialization session still establishes the first successful baseline.

## Freeze initialization inputs while allowing runtime-only refresh

Setup-relevant source or target drift requires cancellation and a new session, even when a separate task authorized the edit. CodeGraph runtime state remains outside that freeze so an idle-exited daemon can be refreshed before the first finish attempt. The boundary avoids both silently changing the accepted input and needlessly restarting for transient runtime state.

## Record success only after terminal cleanup

For initialization, the final setup-version update follows successful private-session cleanup and uses guarded writes. Retain separate source-save, target-apply, cleanup, version-update, and publication outcomes: they can fail independently across filesystems, and recovery must neither erase saved source work nor claim an atomic rollback that did not occur.
