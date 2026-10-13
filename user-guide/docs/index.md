# Kansallisarkisto historical records

An AI assistant can search and read transcribed historical records held by the National Archives of Finland (Kansallisarkisto) for you. You ask a question in plain language, and the assistant finds the documents, reads them, and answers with its sources, linking to the original page image where one exists.

This is made possible by an **MCP server**.

## What is an MCP server?

The Model Context Protocol (MCP) is an open standard that lets AI assistants connect to outside data and tools. With it, the assistant can look things up in a collection at the moment you ask, and show you where the answer came from.

This server connects assistants to historical collections of machine-transcribed archival texts. You add the server's address to your assistant once. After that, based on your questions the assistant decides when to search and which documents to open.

## What can it be used for?

- **Finding documents on a topic** without knowing the right search words or the old spellings.
- **Reading and summarising**: opening a whole charter or court-record page, and following a case or an account over the pages that come before and after.
- **Research support**: collecting the mentions of a person, a place or a practice across centuries, with the sources for each.
- **Exploring**: asking what the collections contain, what locations and periods they cover, before you start exploring them further.
- **Getting from an answer to the source**: the assistant links to the original page image in Astia, Kansallisarkisto's archive service, so you can check it yourself.

## Questions you can try

- *Find medieval documents that mention leprosy in Tallinn*
- *Find court records from the 1700s about horse theft in Turku, and summarise what they say.*
- *What does the bailiff-account collection contain, and which regions and years does it cover?*
- *Provide the transcribed text and image of the document page that contains the information, and also of the page after it.*

## What is included

Three collections avaiable at the [Sisältöhaku](https://sisaltohaku.demo.kansallisarkisto.fi/) service: medieval charters, the Swedish crown's bailiff accounts, and Finnish lower-court records. [Collections](collections.md) describes each of them.

## Please note
 
!!! warning "Please note when using the Sisältöhaku MCP interface"
    -  The records were transcribed by handwriting recognition, so the text contains errors. Older documents are written in early-modern Swedish, Latin or German, in spellings that differ from modern ones. The assistant is not a replacement for the archive: check anything important against the original page image.
    - The AI assistant may misunderstand your question, quote a source incompletely or give inaccurate information in some other way. Always check the answers against the original sources.
    - The service is in a trial phase, so errors are possible.
    - Do not enter sensitive information, such as personal identity numbers, into the service.
    - Kansallisarkisto has built the server code, but the AI assistant, whether it is Mistral, ChatGPT or another, is not maintained or controlled by us. We cannot influence, for example, what the platform does with your data.

## Before you start

[Connect your assistant](connect.md) to the server, then try one of the questions above.