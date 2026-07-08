# Dell Light Theme – Spec

## ADDED Requirements

### Requirement: Dell Brand Light Theme

The application SHALL use a light theme based on Dell brand colors: blue (#0076CE) as the primary accent, white (#FFFFFF) as the main background, and light gray (#F3F4F6 / gray-100) as the secondary background. All pages SHALL use this theme consistently.

#### Scenario: Navigation bar uses Dell blue

- **WHEN** any page loads
- **THEN** the navigation bar has a white background with a bottom border in gray-200
- **AND** the application title "Dell Connectivity Manager" is displayed in dark text
- **AND** active nav links use Dell blue (#0076CE) background with white text
- **AND** inactive nav links use gray-600 text with hover to gray-900

#### Scenario: Page backgrounds are light

- **WHEN** any page renders
- **THEN** the page background is white or gray-50
- **AND** card backgrounds are white with gray-200 borders
- **AND** all body text uses gray-900 (primary) or gray-500 (secondary) colors

#### Scenario: Summary cards use light styling

- **WHEN** dashboard summary cards render
- **THEN** cards have white backgrounds with colored left borders or subtle tinted backgrounds
- **AND** text colors use the accent color for values and gray-600 for labels

#### Scenario: Charts and panels use light backgrounds

- **WHEN** charts or data panels render on Reports, Alerts, or other pages
- **THEN** chart containers have white backgrounds with gray-200 borders
- **AND** chart grid lines use gray-200
- **AND** tooltips use white backgrounds with gray-200 borders

### Requirement: Application Title Rename

The application SHALL be titled "Dell Connectivity Manager" in all user-visible locations.

#### Scenario: Navigation bar title

- **WHEN** the application loads
- **THEN** the navigation bar displays "Dell Connectivity Manager" as the application title

#### Scenario: Browser tab title

- **WHEN** the application loads
- **THEN** the browser tab title reads "Dell Connectivity Manager"
