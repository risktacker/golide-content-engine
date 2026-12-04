# December pack 1: the course (long videos)

Paste the **ElevenLabs copy** into ElevenLabs (voice: Mark - Natural Conversations, Eleven v4). Put the **Studio copy** in the script box when you upload the audio with "Create your own video". Titles go in Studio as written.


---

## Sat 5 Dec · Part 1: Install Claude Code and Run Your First Task

**Characters (ElevenLabs):** 2813

### ElevenLabs copy

[curious] Most people hear Claude Code and picture a programmer in a dark room typing commands nobody else understands. Here's what it really is. It's Claude, the same assistant you already chat with, except it can open the files on your computer, change them, run them and check its own work. You say what you want in plain English, and it does the building.

This is part 1 of a 6 part course. By the end of this video you'll have Claude Code installed, signed in, and you'll have watched it finish its first real task on your machine.

First, what you need. Claude Code comes with the paid Claude plans, that's Pro, Max, Team or Enterprise, or you can pay as you go with a Console account. The cheapest way in is Pro.

Step 1, install it. If a terminal scares you, there's a desktop app, and there are extensions for VS Code and JetBrains. But the terminal is simpler than it looks. Open the official quickstart page, the link is in the description, and copy the one line for your system. There's one for Mac and Linux, and one for Windows PowerShell. Paste it into your terminal and press Enter. That's the whole install.

Step 2, check it worked. Open a new terminal window and type claude, then dash dash version. If you see a version number, you're in. If it says command not found, close the terminal and open a fresh one. That fixes it most of the time.

Step 3, make a folder for your work. Call it my first project. Move into it, type claude and press Enter. The first time, it asks you to log in. Pick your Claude account, approve it in the browser, and come back.

Step 4, your first task. Type this in plain words: create a simple web page that says hello and shows today's date. Now watch what happens. Claude looks at the empty folder, works out a plan, and then asks your permission before it creates the file. That permission step matters. Claude Code doesn't change your files without showing you first, unless you tell it to.

Say yes. Then ask it to open the page for you. And there it is, your first page, built by an assistant you directed with one sentence.

Step 5, learn three keys. Type slash help to see every command. Press Escape to stop Claude in the middle of a task when it heads the wrong way. And press the up arrow to bring back your last message.

[confidently] So here's what you have now. Claude Code installed, logged in, and a working file it built from your words. That's the whole loop you'll use for the rest of this course. You describe, it plans, you approve, it builds.

In part 2 we build a real project, something you'd actually use, and you'll learn how to plan it with Claude before a single file is written. [warmly] Follow the channel so part 2 finds you. And the 3D blocks you see in this course are free on Go-lie-dee dot com, the link is in the description.

### Studio copy

Most people hear Claude Code and picture a programmer in a dark room typing commands nobody else understands. Here's what it really is. It's Claude, the same assistant you already chat with, except it can open the files on your computer, change them, run them and check its own work. You say what you want in plain English, and it does the building.

This is part 1 of a 6 part course. By the end of this video you'll have Claude Code installed, signed in, and you'll have watched it finish its first real task on your machine.

First, what you need. Claude Code comes with the paid Claude plans, that's Pro, Max, Team or Enterprise, or you can pay as you go with a Console account. The cheapest way in is Pro.

Step 1, install it. If a terminal scares you, there's a desktop app, and there are extensions for VS Code and JetBrains. But the terminal is simpler than it looks. Open the official quickstart page, the link is in the description, and copy the one line for your system. There's one for Mac and Linux, and one for Windows PowerShell. Paste it into your terminal and press Enter. That's the whole install.

Step 2, check it worked. Open a new terminal window and type claude, then dash dash version. If you see a version number, you're in. If it says command not found, close the terminal and open a fresh one. That fixes it most of the time.

Step 3, make a folder for your work. Call it my first project. Move into it, type claude and press Enter. The first time, it asks you to log in. Pick your Claude account, approve it in the browser, and come back.

Step 4, your first task. Type this in plain words: create a simple web page that says hello and shows today's date. Now watch what happens. Claude looks at the empty folder, works out a plan, and then asks your permission before it creates the file. That permission step matters. Claude Code doesn't change your files without showing you first, unless you tell it to.

Say yes. Then ask it to open the page for you. And there it is, your first page, built by an assistant you directed with one sentence.

Step 5, learn three keys. Type slash help to see every command. Press Escape to stop Claude in the middle of a task when it heads the wrong way. And press the up arrow to bring back your last message.

So here's what you have now. Claude Code installed, logged in, and a working file it built from your words. That's the whole loop you'll use for the rest of this course. You describe, it plans, you approve, it builds.

In part 2 we build a real project, something you'd actually use, and you'll learn how to plan it with Claude before a single file is written. Follow the channel so part 2 finds you. And the 3D blocks you see in this course are free on golidee.com, the link is in the description.


---

## Tue 8 Dec · Part 2: Build Your First Real Project (Plan It First)

**Characters (ElevenLabs):** 2757

### ElevenLabs copy

[curious] The biggest mistake beginners make with Claude Code is one giant message. Build me an app. Claude starts writing straight away, guesses half of what you wanted, and an hour later you're untangling a mess. The fix is one habit: plan first, then build.

This is part 2 of the course. Today you'll build a habit tracker you can really use, and you'll do it the way people who use Claude Code every day do it.

Step 1, pick something small and useful. Ours is a habit tracker on one web page. You can add a habit, tick it off for today, and it still remembers your ticks after you close the browser. Small enough to finish in one sitting, real enough to use tomorrow.

Step 2, switch on plan mode. Press Shift and Tab until you see plan mode at the bottom of the screen. In plan mode Claude only reads and thinks. It won't touch a single file, so you can talk the whole thing through first.

Step 3, describe the goal and the must haves. Something like this. Build a habit tracker as one web page. I can add a habit, tick it for today, and it remembers after I close the browser. Keep it simple, no sign in. Then add one more line that changes everything: ask me anything you need to know before you plan.

Claude will come back with questions. Dark or light theme? Should ticks reset at midnight? Answer them. Every answer is a guess it won't have to make.

Step 4, read the plan before you approve it. This is where you catch the problems that cost an hour later. If something's wrong, say so in plain words. Store everything in the browser, not on a server. Make the tick buttons bigger. When the plan reads right, approve it.

Step 5, let it build, then test it like a user, not like a programmer. Add three habits. Tick two. Close the browser, open it again. Are your ticks still there?

Step 6, when something breaks, describe what you saw, not what you think the fix is. When I reopen the page, my ticks are gone. That's enough. Claude finds the cause and fixes it, and it explains what went wrong if you ask.

Step 7, save your work. Ask Claude to set up git for this folder and commit everything with a clear message. Now every working version is saved. If a later change breaks something, you just ask it to go back to the last commit.

[confidently] So here's your result. A habit tracker that works, saved safely, and a habit that's worth more than the app. Plan, build, test, save. You'll use those four steps on every project from now on.

In part 3 we fix the thing that annoys everyone. Claude forgets your rules every time you start a new session. There's one file that solves it. [warmly] Follow the channel so part 3 finds you. And the 3D blocks you see in this course are free on Go-lie-dee dot com, the link is in the description.

### Studio copy

The biggest mistake beginners make with Claude Code is one giant message. Build me an app. Claude starts writing straight away, guesses half of what you wanted, and an hour later you're untangling a mess. The fix is one habit: plan first, then build.

This is part 2 of the course. Today you'll build a habit tracker you can really use, and you'll do it the way people who use Claude Code every day do it.

Step 1, pick something small and useful. Ours is a habit tracker on one web page. You can add a habit, tick it off for today, and it still remembers your ticks after you close the browser. Small enough to finish in one sitting, real enough to use tomorrow.

Step 2, switch on plan mode. Press Shift and Tab until you see plan mode at the bottom of the screen. In plan mode Claude only reads and thinks. It won't touch a single file, so you can talk the whole thing through first.

Step 3, describe the goal and the must haves. Something like this. Build a habit tracker as one web page. I can add a habit, tick it for today, and it remembers after I close the browser. Keep it simple, no sign in. Then add one more line that changes everything: ask me anything you need to know before you plan.

Claude will come back with questions. Dark or light theme? Should ticks reset at midnight? Answer them. Every answer is a guess it won't have to make.

Step 4, read the plan before you approve it. This is where you catch the problems that cost an hour later. If something's wrong, say so in plain words. Store everything in the browser, not on a server. Make the tick buttons bigger. When the plan reads right, approve it.

Step 5, let it build, then test it like a user, not like a programmer. Add three habits. Tick two. Close the browser, open it again. Are your ticks still there?

Step 6, when something breaks, describe what you saw, not what you think the fix is. When I reopen the page, my ticks are gone. That's enough. Claude finds the cause and fixes it, and it explains what went wrong if you ask.

Step 7, save your work. Ask Claude to set up git for this folder and commit everything with a clear message. Now every working version is saved. If a later change breaks something, you just ask it to go back to the last commit.

So here's your result. A habit tracker that works, saved safely, and a habit that's worth more than the app. Plan, build, test, save. You'll use those four steps on every project from now on.

In part 3 we fix the thing that annoys everyone. Claude forgets your rules every time you start a new session. There's one file that solves it. Follow the channel so part 3 finds you. And the 3D blocks you see in this course are free on golidee.com, the link is in the description.


---

## Thu 10 Dec · Part 3: Make Claude Remember Your Rules With CLAUDE.md

**Characters (ElevenLabs):** 2407

### ElevenLabs copy

[curious] You tell Claude to use a dark theme. It does. The next day you start a new session, and it's back to white. You tell it again. And again. That's not Claude being stubborn. Every session starts fresh. It simply doesn't know what you told it yesterday.

This is part 3 of the course, and today we fix that for good with one plain text file called CLAUDE.md. Claude reads it at the start of every session in that project, before you type anything.

Step 1, let Claude write the first version. Open your project from part 2, start Claude Code and type slash init. Claude reads your whole project and writes a CLAUDE.md for you. How to run it, how it's laid out, what it's built with.

Step 2, cut it down. This is the part people skip. Every line in that file is read every single session, so every line costs a little of your usage. Keep only what Claude couldn't work out by itself. How to run and test the project. The rules that matter to you. Dark theme everywhere. Never delete saved habits. Explain every change in one plain sentence. Delete the rest.

Step 3, use the two strike rule. Anthropic's own docs put it simply. If Claude gets the same convention wrong twice, add it to CLAUDE.md. Not before. That keeps the file short and full of things that actually happened.

Step 4, know the two levels. The CLAUDE.md inside your project is for that project. It travels with the folder, so anyone you share it with gets the same rules. There's also a personal one in the Claude folder in your home directory. Rules in that one follow you into every project. That's the place for how you like to work. Short answers. Ask before deleting anything.

Step 5, test it. Type slash clear to start a clean session. Then ask for something your rules cover, like adding a new page. If it comes out dark, and Claude tells you what it changed in one sentence, your rules are working.

[confidently] So here's your result. Claude starts every session already knowing your project and your rules. You stop repeating yourself, and your results get more consistent from the very first message.

In part 4 we go further. Skills, so Claude can repeat a whole job with one short command, and subagents, extra workers that take a task off your main conversation. [warmly] Follow the channel so part 4 finds you. And the 3D blocks you see in this course are free on Go-lie-dee dot com, the link is in the description.

### Studio copy

You tell Claude to use a dark theme. It does. The next day you start a new session, and it's back to white. You tell it again. And again. That's not Claude being stubborn. Every session starts fresh. It simply doesn't know what you told it yesterday.

This is part 3 of the course, and today we fix that for good with one plain text file called CLAUDE.md. Claude reads it at the start of every session in that project, before you type anything.

Step 1, let Claude write the first version. Open your project from part 2, start Claude Code and type slash init. Claude reads your whole project and writes a CLAUDE.md for you. How to run it, how it's laid out, what it's built with.

Step 2, cut it down. This is the part people skip. Every line in that file is read every single session, so every line costs a little of your usage. Keep only what Claude couldn't work out by itself. How to run and test the project. The rules that matter to you. Dark theme everywhere. Never delete saved habits. Explain every change in one plain sentence. Delete the rest.

Step 3, use the two strike rule. Anthropic's own docs put it simply. If Claude gets the same convention wrong twice, add it to CLAUDE.md. Not before. That keeps the file short and full of things that actually happened.

Step 4, know the two levels. The CLAUDE.md inside your project is for that project. It travels with the folder, so anyone you share it with gets the same rules. There's also a personal one in the Claude folder in your home directory. Rules in that one follow you into every project. That's the place for how you like to work. Short answers. Ask before deleting anything.

Step 5, test it. Type slash clear to start a clean session. Then ask for something your rules cover, like adding a new page. If it comes out dark, and Claude tells you what it changed in one sentence, your rules are working.

So here's your result. Claude starts every session already knowing your project and your rules. You stop repeating yourself, and your results get more consistent from the very first message.

In part 4 we go further. Skills, so Claude can repeat a whole job with one short command, and subagents, extra workers that take a task off your main conversation. Follow the channel so part 4 finds you. And the 3D blocks you see in this course are free on golidee.com, the link is in the description.


---

## Sat 12 Dec · Part 4: Skills and Subagents, Explained Simply

**Characters (ElevenLabs):** 2589

### ElevenLabs copy

[curious] If you've been using Claude Code for a while, you've probably caught yourself typing the same long instructions again and again. Write the release notes like last time. Check the code the way I showed you. There are two features built exactly for this, and most beginners never touch them.

This is part 4 of the course. Today you'll make one skill and one subagent, and you'll know which one to reach for.

First, skills. A skill is a set of instructions saved as a file, so Claude can do a whole job from one short command. You call it with a slash and its name, or Claude picks it up by itself when your request matches it.

Step 1, make one. In your project, inside the dot claude folder, make a folder called skills, and inside that a folder named after your skill. Let's call it release notes. In there goes one file, SKILL.md.

Step 2, write it. A name. One line saying when to use it, because that line is how Claude decides. Then the steps. Read the commits since the last release. Group them into new, fixed and changed. Write one plain sentence for each.

Step 3, run it. Type slash release notes, and the whole job happens. And here's the shortcut. After you've done a job well together, just ask Claude to turn what you just did into a skill. It writes the file for you.

Now subagents. A subagent is a separate worker with its own clean conversation. You hand it one task, it does the work on its own, and it brings back a short summary. Your main chat stays clean, because all the reading and searching happened somewhere else.

Step 4, make one. Type slash agents and create a new one. Let's make a reviewer. Its job is to read your latest changes and list anything risky before you commit. Give it a clear description, only the tools it needs, and a model.

Step 5, pick a cheaper model for simple jobs. A reviewer doesn't need the biggest model you have. Sonnet or Haiku does the job and uses far less of your limit.

Step 6, keep each subagent to one job. Give it the task, let it report back, and let it finish. Subagents that sit around waiting for more work keep using your limit.

[confidently] So here's how to choose. A skill is know how you want to reuse. A subagent is a worker you want kept separate. Repeat a job, make a skill. Big job that would flood your chat, send a subagent.

In part 5 we connect Claude Code to the tools your work actually lives in, like GitHub, with something called MCP. [warmly] Follow the channel so part 5 finds you. And the 3D blocks you see in this course are free on Go-lie-dee dot com, the link is in the description.

### Studio copy

If you've been using Claude Code for a while, you've probably caught yourself typing the same long instructions again and again. Write the release notes like last time. Check the code the way I showed you. There are two features built exactly for this, and most beginners never touch them.

This is part 4 of the course. Today you'll make one skill and one subagent, and you'll know which one to reach for.

First, skills. A skill is a set of instructions saved as a file, so Claude can do a whole job from one short command. You call it with a slash and its name, or Claude picks it up by itself when your request matches it.

Step 1, make one. In your project, inside the dot claude folder, make a folder called skills, and inside that a folder named after your skill. Let's call it release notes. In there goes one file, SKILL.md.

Step 2, write it. A name. One line saying when to use it, because that line is how Claude decides. Then the steps. Read the commits since the last release. Group them into new, fixed and changed. Write one plain sentence for each.

Step 3, run it. Type slash release notes, and the whole job happens. And here's the shortcut. After you've done a job well together, just ask Claude to turn what you just did into a skill. It writes the file for you.

Now subagents. A subagent is a separate worker with its own clean conversation. You hand it one task, it does the work on its own, and it brings back a short summary. Your main chat stays clean, because all the reading and searching happened somewhere else.

Step 4, make one. Type slash agents and create a new one. Let's make a reviewer. Its job is to read your latest changes and list anything risky before you commit. Give it a clear description, only the tools it needs, and a model.

Step 5, pick a cheaper model for simple jobs. A reviewer doesn't need the biggest model you have. Sonnet or Haiku does the job and uses far less of your limit.

Step 6, keep each subagent to one job. Give it the task, let it report back, and let it finish. Subagents that sit around waiting for more work keep using your limit.

So here's how to choose. A skill is know how you want to reuse. A subagent is a worker you want kept separate. Repeat a job, make a skill. Big job that would flood your chat, send a subagent.

In part 5 we connect Claude Code to the tools your work actually lives in, like GitHub, with something called MCP. Follow the channel so part 5 finds you. And the 3D blocks you see in this course are free on golidee.com, the link is in the description.


---

## Tue 15 Dec · Part 5: Connect Claude Code to Your Tools With MCP

**Characters (ElevenLabs):** 2280

### ElevenLabs copy

[curious] Claude Code can read and change everything in your project folder. But most of your work doesn't live there. Your issues are on GitHub. Your notes are in Notion. Your data sits in a database. Until Claude can reach those, you're the one copying things back and forth.

This is part 5 of the course, and the bridge is called MCP, the Model Context Protocol. It's an open standard. An MCP server is a small connector that gives Claude a set of tools for one service. Read my issues. Create a page. Run a query.

Step 1, find the server for your tool. Most big services now publish their own. Check the service's docs for its MCP page, or the MCP section in the Claude Code docs. Use the official one when there is one.

Step 2, add it. In your terminal, the command starts with claude mcp add, then a name you choose, then the address or command the service gives you. Copy it from their docs rather than typing it. Done right, it's one line.

Step 3, check it's connected. Start Claude Code and type slash mcp. You'll see every server, whether it's connected, and a way to sign in to the ones that need your account.

Step 4, use it in plain words. List my open GitHub issues and fix the smallest one. That one sentence makes Claude read the issue on GitHub, change the code in your folder, and tell you what it did. That's the moment it stops feeling like a chat and starts feeling like a teammate.

Step 5, only keep what you use. Every connected server adds its tools to every session, and Anthropic says plainly that tools and connectors are token heavy. Ten servers you never use are a slow leak on your limit. Connect what today's work needs and switch the rest off.

Step 6, stay safe. A server acts with your account. Only add servers from the service itself or sources you trust, and read what it can do before you give it access.

[confidently] So here's your result. Claude Code can now reach the places your work actually lives, and you've got one command to check what's connected at any time.

In part 6 we put the whole course together. One session, from an empty folder to a live page on the internet. [warmly] Follow the channel so part 6 finds you. And the 3D blocks you see in this course are free on Go-lie-dee dot com, the link is in the description.

### Studio copy

Claude Code can read and change everything in your project folder. But most of your work doesn't live there. Your issues are on GitHub. Your notes are in Notion. Your data sits in a database. Until Claude can reach those, you're the one copying things back and forth.

This is part 5 of the course, and the bridge is called MCP, the Model Context Protocol. It's an open standard. An MCP server is a small connector that gives Claude a set of tools for one service. Read my issues. Create a page. Run a query.

Step 1, find the server for your tool. Most big services now publish their own. Check the service's docs for its MCP page, or the MCP section in the Claude Code docs. Use the official one when there is one.

Step 2, add it. In your terminal, the command starts with claude mcp add, then a name you choose, then the address or command the service gives you. Copy it from their docs rather than typing it. Done right, it's one line.

Step 3, check it's connected. Start Claude Code and type slash mcp. You'll see every server, whether it's connected, and a way to sign in to the ones that need your account.

Step 4, use it in plain words. List my open GitHub issues and fix the smallest one. That one sentence makes Claude read the issue on GitHub, change the code in your folder, and tell you what it did. That's the moment it stops feeling like a chat and starts feeling like a teammate.

Step 5, only keep what you use. Every connected server adds its tools to every session, and Anthropic says plainly that tools and connectors are token heavy. Ten servers you never use are a slow leak on your limit. Connect what today's work needs and switch the rest off.

Step 6, stay safe. A server acts with your account. Only add servers from the service itself or sources you trust, and read what it can do before you give it access.

So here's your result. Claude Code can now reach the places your work actually lives, and you've got one command to check what's connected at any time.

In part 6 we put the whole course together. One session, from an empty folder to a live page on the internet. Follow the channel so part 6 finds you. And the 3D blocks you see in this course are free on golidee.com, the link is in the description.


---

## Thu 17 Dec · Part 6: From Empty Folder to Live Website in One Session

**Characters (ElevenLabs):** 2247

### ElevenLabs copy

[curious] Over five videos you've learned the pieces. Today we put them together and ship something real. One session, from an empty folder to a link you can send to anyone.

This is the last part of the course. We're building a personal link page, one page with your name, a short line about you and buttons to everything you do. And it'll be live on the internet for free.

Step 1, plan it. New folder, start Claude Code, switch on plan mode with Shift and Tab. Describe it. A one page site with my name, one line about me, and buttons to my YouTube, my email and my projects. Clean, works on phones. Ask me anything before you plan. Answer its questions, read the plan, approve it.

Step 2, set your rules. Type slash init, then cut the file down to what matters. Mobile first. Keep it to one page. Explain every change in one sentence.

Step 3, build and test. Let it build, then open the page on your computer, and shrink the window to phone size. Click every button. Anything wrong, say what you saw.

Step 4, get a second pair of eyes. Ask your reviewer subagent from part 4 to check the changes before you save anything. It reports back, Claude fixes what it found.

Step 5, save it to GitHub. Ask Claude to set up git, commit everything, and create a GitHub repository for it. If you connected GitHub in part 5, it can do this for you. If not, it walks you through it.

Step 6, put it live. Ask Claude how to switch on GitHub Pages for this repository, and follow along. It's free, and in a minute or two you get a real web address.

Step 7, change something. Ask for a new button, test it, commit and push. Refresh the live page. That's how every update works from now on.

[confidently] So here's what you finished with. A live website you built by describing it. And the whole course in one breath. Part 1, install and run your first task. Part 2, plan before you build. Part 3, CLAUDE.md so Claude remembers your rules. Part 4, skills and subagents. Part 5, MCP to reach your tools. Part 6, ship it.

If you built along with me, drop your link in the comments. I'd love to see it. [warmly] Follow the channel for what comes next. And the 3D blocks you saw in this course are free on Go-lie-dee dot com, the link is in the description.

### Studio copy

Over five videos you've learned the pieces. Today we put them together and ship something real. One session, from an empty folder to a link you can send to anyone.

This is the last part of the course. We're building a personal link page, one page with your name, a short line about you and buttons to everything you do. And it'll be live on the internet for free.

Step 1, plan it. New folder, start Claude Code, switch on plan mode with Shift and Tab. Describe it. A one page site with my name, one line about me, and buttons to my YouTube, my email and my projects. Clean, works on phones. Ask me anything before you plan. Answer its questions, read the plan, approve it.

Step 2, set your rules. Type slash init, then cut the file down to what matters. Mobile first. Keep it to one page. Explain every change in one sentence.

Step 3, build and test. Let it build, then open the page on your computer, and shrink the window to phone size. Click every button. Anything wrong, say what you saw.

Step 4, get a second pair of eyes. Ask your reviewer subagent from part 4 to check the changes before you save anything. It reports back, Claude fixes what it found.

Step 5, save it to GitHub. Ask Claude to set up git, commit everything, and create a GitHub repository for it. If you connected GitHub in part 5, it can do this for you. If not, it walks you through it.

Step 6, put it live. Ask Claude how to switch on GitHub Pages for this repository, and follow along. It's free, and in a minute or two you get a real web address.

Step 7, change something. Ask for a new button, test it, commit and push. Refresh the live page. That's how every update works from now on.

So here's what you finished with. A live website you built by describing it. And the whole course in one breath. Part 1, install and run your first task. Part 2, plan before you build. Part 3, CLAUDE.md so Claude remembers your rules. Part 4, skills and subagents. Part 5, MCP to reach your tools. Part 6, ship it.

If you built along with me, drop your link in the comments. I'd love to see it. Follow the channel for what comes next. And the 3D blocks you saw in this course are free on golidee.com, the link is in the description.
