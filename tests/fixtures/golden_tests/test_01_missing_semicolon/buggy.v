module simple_counter(
    input clk,
    input rst,
    output reg [7:0] count
);
    always @(posedge clk) begin
        if (rst)
            count <= 8'b0  // MISSING SEMICOLON - This is the bug!
        else
            count <= count + 1;
    end
endmodule
