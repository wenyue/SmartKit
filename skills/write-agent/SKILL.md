---
name: write-agent
description: Create or revise a named Agent's description and instructions for a delegated task.
disable-model-invocation: true
---

# Write Agent

Start with a typical handoff. What work will the parent delegate, what input will it supply, and what result does it need back? Find where the target project maintains the Agent's name, description, instructions, and settings. Some projects own the host definition directly. Others generate it from a registry and a separate instructions file. Edit the owning sources and preserve the role's existing settings, including who may invoke it, unless the request changes them.

## Write the description for the parent

Describe when to delegate and what the parent will receive. Use details the parent knows before delegation. If the choice of model matters, describe the capability the task needs in terms that survive model upgrades. A fast, lightweight model suits routine checks with clear results. Medium reasoning can help when the Agent must decide which checks cover a change. These are preferences the parent can apply among available models. Use a fixed model or reasoning setting when the user requests one and the host supports it.

For example, a verifier's description could read “Verifies a completed change and returns a verdict with supporting diagnostics. Prefer a fast, lightweight model for routine checks.”

## Write the instructions for the delegated Agent

When an existing Skill owns the task, read its entry and confirm how the Agent can invoke it in the target project. Point the Agent to that entry, identify the input to pass, and say what to return to the parent. If the role serves several Skills, name the task that selects each one. Keep each procedure in its Skill so changes to it reach every caller. If the required Skill is missing or its invocation policy prevents use, have the Agent report that prerequisite and leave the dependent work incomplete.

For the verifier above, the instructions might say “Apply the project's verification Skill to the completed change and comparison point supplied by the parent. Return its verdict and diagnostics. If you cannot load the Skill, report which prerequisite is missing.” Replace the illustrative Skill reference with the project's actual entry when writing the definition.

For a task the Agent owns directly, put the necessary steps, permitted actions, and completion condition in its instructions. Give the parent a clear handoff when the next decision falls outside the role.

## Check the definition in its project

Read the description against a realistic request, then follow the body from that same input to the promised result. Check that the name is discoverable through the project's intended route and each required Skill is reachable there. Use the project's supported checks for its definition format and any generated outputs. Report the changed sources, check results, and any unresolved dependency or unavailable check.
