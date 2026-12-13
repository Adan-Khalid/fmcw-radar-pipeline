function saveFigure(fig, file)
%SAVEFIGURE Save a figure as a 150 dpi PNG and check that the file is not empty.
%   fmcw.saveFigure(fig, file) tries exportgraphics, then print. If both give an empty
%   file, it makes the figure visible and tries again, last with getframe and imwrite.
%   In MATLAB Online exportgraphics once wrote empty files for some hidden figures
%   without any error, so the size is checked after every attempt. If every attempt
%   gives an empty file it stops with an error, and the study is recorded as FAIL
%   with that reason instead of passing with an empty figure.

attempts = {'exportgraphics', 'print', 'exportgraphics, figure shown', ...
    'print, figure shown', 'getframe, figure shown'};
[~, name, ext] = fileparts(file);
for i = 1:numel(attempts)
    if i == 3
        fig.Visible = 'on';
    end
    if isfile(file)
        delete(file);
    end
    try
        drawnow;
        if i >= 3
            pause(0.5);   % give a shown figure time to render
        end
        switch i
            case {1, 3}
                exportgraphics(fig, file, 'Resolution', 150);
            case {2, 4}
                print(fig, file, '-dpng', '-r150');
            otherwise
                imwrite(frame2im(getframe(fig)), file);
        end
    catch err
        fprintf('%s failed for %s%s: %s\n', attempts{i}, name, ext, err.message);
    end
    info = dir(file);
    if ~isempty(info) && info.bytes > 0
        fprintf('Saved %s%s (%.0f KB, %s)\n', name, ext, info.bytes / 1024, attempts{i});
        return
    end
end
error('fmcw:emptyFigure', '%s%s stayed empty after %d ways of saving it', name, ext, ...
    numel(attempts));
end
